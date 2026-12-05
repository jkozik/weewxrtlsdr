"""
tab5mqtt.py -- publish a small, fixed set of current conditions to MQTT for
the M5Stack Tab5 dashboard (github.com/jkozik/esphome).

Publish-only: it never modifies LOOP packets, archive records or the database.
Every handler catches its own exceptions, so a broker outage or a bug here can
only stop the Tab5 feed, never weewx.

Topics (retained, US units, plain numbers so ESPHome mqtt_subscribe can read
them directly), under topic_prefix (default "weather"):

    weather/outTemp          degF
    weather/outHumidity      %
    weather/inTemp           degF   (merged in from m5-env3 by MQTTSubscribe)
    weather/windSpeed        mph
    weather/windGust         mph
    weather/windDir          degrees (blank when calm)
    weather/barometer        inHg
    weather/barometerTrend   inHg change over the last 3 hours
    weather/rainRate         in/hr
    weather/dayRain          in, since local midnight
    weather/dateTime         epoch seconds of the newest LOOP packet
    weather/loop             all of the above as one JSON object
    weather/status           "online" / "offline" (last will)

weewx.conf:

    [Tab5MQTT]
        enable = true
        host = 192.168.100.174
        port = 1883
        topic_prefix = weather
        publish_interval = 10      # seconds between publishes

    [Engine] [[Services]] report_services = ..., user.tab5mqtt.Tab5MQTT

dayRain = SUM(rain) in the archive since midnight, plus the rain in LOOP
packets that arrived after the last archive record (the same total weewx
reports use, kept current between archive records).
barometerTrend = latest barometer minus the archive barometer closest to 3 h
ago (only if a record within 30 min of that exists).
"""

import json
import logging
import time

import paho.mqtt.client as mqtt

import weewx
import weewx.units
import weeutil.weeutil
from weeutil.weeutil import to_bool, to_int
from weewx.engine import StdService

VERSION = "0.1"

log = logging.getLogger(__name__)

# observation -> decimals to round to
FIELDS = {
    'outTemp': 1,
    'outHumidity': 0,
    'inTemp': 1,
    'windSpeed': 1,
    'windGust': 1,
    'windDir': 0,
    'barometer': 3,
    'rainRate': 2,
}


class Tab5MQTT(StdService):

    def __init__(self, engine, config_dict):
        super().__init__(engine, config_dict)
        cfg = config_dict.get('Tab5MQTT', {})
        if not to_bool(cfg.get('enable', False)):
            log.info("tab5mqtt: disabled ([Tab5MQTT] enable is not true)")
            return

        self.host = cfg.get('host', 'localhost')
        self.port = to_int(cfg.get('port', 1883))
        self.prefix = cfg.get('topic_prefix', 'weather').rstrip('/')
        self.interval = to_int(cfg.get('publish_interval', 10))
        self.binding = cfg.get('binding', 'wx_binding')

        self.current = {}           # latest value of each FIELDS observation
        self.packet_time = None
        self.last_publish = 0
        self.day_start = None       # start of the day the totals belong to
        self.db_day_rain = None     # archive SUM(rain) for that day
        self.loop_rain = 0.0        # LOOP rain since the last archive record
        self.last_archive_ts = 0
        self.baro_trend = None
        self.db_barometer = None

        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                                  client_id='weewx-rtldavis-tab5mqtt')
        self.client.max_queued_messages_set(200)   # bounded if broker is down
        self.client.will_set(self._t('status'), 'offline', qos=0, retain=True)
        self.client.on_connect = self._on_connect
        # connect_async + loop_start: never blocks weewx startup, and paho's
        # network thread reconnects by itself after a broker restart.
        self.client.connect_async(self.host, self.port, keepalive=60)
        self.client.loop_start()

        try:
            self._refresh_from_db(time.time())
        except Exception as e:
            log.error("tab5mqtt: initial database read failed: %s", e)

        self.bind(weewx.NEW_LOOP_PACKET, self.new_loop_packet)
        self.bind(weewx.NEW_ARCHIVE_RECORD, self.new_archive_record)
        log.info("tab5mqtt %s: publishing to %s:%s under '%s/' every %ss",
                 VERSION, self.host, self.port, self.prefix, self.interval)

    # ------------------------------------------------------------------ MQTT
    def _t(self, name):
        return "%s/%s" % (self.prefix, name)

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code == 0:
            log.info("tab5mqtt: connected to broker %s:%s", self.host, self.port)
            client.publish(self._t('status'), 'online', qos=0, retain=True)
        else:
            log.error("tab5mqtt: broker refused connection: %s", reason_code)

    # -------------------------------------------------------------- database
    def _refresh_from_db(self, ts):
        """Re-read today's archived rain and the 3-hour barometer trend."""
        dbm = self.engine.db_binder.get_manager(self.binding)
        span = weeutil.weeutil.archiveDaySpan(ts)
        row = dbm.getSql("SELECT SUM(rain) FROM %s WHERE dateTime > ? AND dateTime <= ?"
                         % dbm.table_name, (span.start, span.stop))
        self.day_start = span.start
        self.db_day_rain = (row[0] if row and row[0] is not None else 0.0)

        # barometer trend over 3 hours, from archive records
        now_row = dbm.getSql("SELECT dateTime, barometer FROM %s WHERE barometer IS NOT NULL "
                             "ORDER BY dateTime DESC LIMIT 1" % dbm.table_name)
        self.baro_trend = None
        # LOOP packets here carry barometer=None (weewx fills it in only on
        # archive records), so the archive value is the fallback
        self.db_barometer = now_row[1] if now_row else None
        if now_row:
            target = now_row[0] - 3 * 3600
            old_row = dbm.getSql("SELECT dateTime, barometer FROM %s WHERE barometer IS NOT NULL "
                                 "AND dateTime BETWEEN ? AND ? ORDER BY ABS(dateTime - ?) LIMIT 1"
                                 % dbm.table_name, (target - 1800, target + 1800, target))
            if old_row:
                self.baro_trend = now_row[1] - old_row[1]

    # ---------------------------------------------------------------- events
    def new_loop_packet(self, event):
        try:
            pkt = event.packet
            if pkt.get('usUnits') != weewx.US:
                pkt = weewx.units.to_US(pkt)
            ts = pkt.get('dateTime', time.time())
            self.packet_time = ts

            # local midnight passed: start a new day's total
            if weeutil.weeutil.archiveDaySpan(ts).start != self.day_start:
                self._refresh_from_db(ts)
                self.loop_rain = 0.0

            if ts > self.last_archive_ts and pkt.get('rain') is not None:
                self.loop_rain += pkt['rain']

            # keep the last good value: many LOOP packets carry None for
            # fields that only some packets (or only archive records) fill in
            for obs in FIELDS:
                if pkt.get(obs) is not None:
                    self.current[obs] = pkt[obs]

            if time.time() - self.last_publish >= self.interval:
                self._publish()
        except Exception as e:
            log.error("tab5mqtt: LOOP handling failed: %s", e)

    def new_archive_record(self, event):
        try:
            self.last_archive_ts = event.record['dateTime']
            self.loop_rain = 0.0            # that rain is in the database now
            self._refresh_from_db(event.record['dateTime'])
        except Exception as e:
            log.error("tab5mqtt: archive handling failed: %s", e)

    # --------------------------------------------------------------- publish
    def _publish(self):
        self.last_publish = time.time()
        data = {}
        for obs, nd in FIELDS.items():
            v = self.current.get(obs)
            if v is None and obs == 'barometer':
                v = self.db_barometer
            if v is None:
                data[obs] = None
            else:
                data[obs] = int(round(v)) if nd == 0 else round(v, nd)
        if self.db_day_rain is not None:
            data['dayRain'] = round(self.db_day_rain + self.loop_rain, 2)
        data['barometerTrend'] = (round(self.baro_trend, 3)
                                  if self.baro_trend is not None else None)
        data['dateTime'] = int(self.packet_time) if self.packet_time else None

        for k, v in data.items():
            self.client.publish(self._t(k), '' if v is None else str(v),
                                qos=0, retain=True)
        self.client.publish(self._t('loop'), json.dumps(data), qos=0, retain=True)

    def shutDown(self):
        try:
            if hasattr(self, 'client'):
                self.client.publish(self._t('status'), 'offline', qos=0, retain=True)
                self.client.loop_stop()
                self.client.disconnect()
        except Exception:
            pass
