"""Once-a-day sanity audit of yesterday's weewxrtlsdr archive, for Zabbix.

Prints "OK", or a short "; "-separated list of what looks wrong, e.g.
  "rain 1.28in in one 5-min record at 03:55; outHumidity stuck at 88 all day"
The Zabbix trigger fires (Information) when the value is not "OK".

Reads the database read-only, so it never blocks weewx. "Yesterday" is the
local (America/Chicago) calendar day, the same day the NOAA report uses.

Added 2026-12-13 after fake 1.28in rain spikes (rtldavis rain counter
glitch) reached the NOAA reports unnoticed. Thresholds are deliberately
loose: they catch sensor/driver garbage, not unusual weather.
"""
import datetime
import sqlite3
import sys
import time
from zoneinfo import ZoneInfo

DB = "/home/jkozik/projects/weewxrtlsdr/data/archive/weewx.sdb"
TZ = ZoneInfo("America/Chicago")

RAIN_STEP_MAX = 0.50      # in per 5-min record (extreme storms ~0.4)
RAIN_DAY_MAX = 5.0        # in per day
RAINRATE_MAX = 10.0       # in/hr
TEMP_RANGE = (-35, 110)   # degF
TEMP_STEP_MAX = 10.0      # degF between consecutive 5-min records
HUM_STEP_MAX = 30.0       # % between consecutive records
BARO_RANGE = (28.5, 31.2) # inHg
BARO_STEP_MAX = 0.10      # inHg between consecutive records
GUST_MAX = 80.0           # mph
MIN_RECORDS = 270         # of 288 (5-min archive); fewer = reception gaps
# Internal consistency (readings that contradict each other):
RAIN_MIN_HUMIDITY = 40    # % ; healthy-sensor history 2019-2024 (weewx51):
                          # rain never fell below 48%, 99% of rain at >= 50%
DEW_OVER_TEMP = 0.5       # degF ; dew point cannot exceed air temperature
GUST_UNDER_SPEED = 0.5    # mph ; gust cannot be less than average speed
# Dead anemometer: the day's highest gust is 0. The station is sheltered (a
# quarter of days are >90% calm), but in 2019-2026 history even the calmest
# working day peaked at >= 1 mph; every 0-gust day was inside a dead spell
# (longest: 102 days, 2025-11-02 to 2026-02-11).
DEAD_WIND_GUST = 1.0      # mph ; day max gust below this = dead

problems = []


def hhmm(ts):
    return datetime.datetime.fromtimestamp(ts, TZ).strftime("%H:%M")


def main():
    today = datetime.datetime.now(TZ).replace(hour=0, minute=0, second=0,
                                              microsecond=0)
    yday = today - datetime.timedelta(days=1)
    start, end = int(yday.timestamp()), int(today.timestamp())

    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=5)
    rows = con.execute(
        "select dateTime, rain, rainRate, outTemp, outHumidity, barometer,"
        " windGust, dewpoint, windSpeed from archive where dateTime > ? and dateTime <= ?"
        " order by dateTime", (start, end)).fetchall()
    con.close()

    if len(rows) < MIN_RECORDS:
        problems.append(f"only {len(rows)} of 288 records")
    if not rows:
        return

    rain_total = 0.0
    prev = None
    for ts, rain, rate, temp, hum, baro, gust, _, _ in rows:
        if rain is not None:
            rain_total += rain
            if rain > RAIN_STEP_MAX:
                problems.append(f"rain {rain:.2f}in in one record at {hhmm(ts)}")
        if rate is not None and rate > RAINRATE_MAX:
            problems.append(f"rainRate {rate:.1f}in/hr at {hhmm(ts)}")
        if temp is not None and not TEMP_RANGE[0] <= temp <= TEMP_RANGE[1]:
            problems.append(f"outTemp {temp:.1f}F at {hhmm(ts)}")
        if hum is not None and not 1 <= hum <= 100:
            problems.append(f"outHumidity {hum:.0f}% at {hhmm(ts)}")
        if baro is not None and not BARO_RANGE[0] <= baro <= BARO_RANGE[1]:
            problems.append(f"barometer {baro:.2f}inHg at {hhmm(ts)}")
        if gust is not None and gust > GUST_MAX:
            problems.append(f"windGust {gust:.0f}mph at {hhmm(ts)}")
        if prev:
            _, _, _, ptemp, phum, pbaro, _ = prev
            if None not in (temp, ptemp) and abs(temp - ptemp) > TEMP_STEP_MAX:
                problems.append(f"outTemp jumped {ptemp:.1f}->{temp:.1f}F at {hhmm(ts)}")
            if None not in (hum, phum) and abs(hum - phum) > HUM_STEP_MAX:
                problems.append(f"outHumidity jumped {phum:.0f}->{hum:.0f}% at {hhmm(ts)}")
            if None not in (baro, pbaro) and abs(baro - pbaro) > BARO_STEP_MAX:
                problems.append(f"barometer jumped {pbaro:.2f}->{baro:.2f} at {hhmm(ts)}")
        prev = (ts, rain, rate, temp, hum, baro, gust)

    consistency(rows)

    # A dead anemometer shows either as gust 0 all day or (imported Cumulus
    # history) as no wind values at all.
    gusts = [r[6] for r in rows if r[6] is not None]
    if len(rows) >= MIN_RECORDS // 2:
        if len(gusts) < len(rows) // 2:
            problems.append(f"windGust missing in {len(rows) - len(gusts)} records (anemometer dead?)")
        elif max(gusts) < DEAD_WIND_GUST:
            problems.append("windGust 0 all day (anemometer dead?)")

    if rain_total > RAIN_DAY_MAX:
        problems.append(f"day rain {rain_total:.2f}in")

    # A sensor that reports the identical value all day has usually failed
    # (e.g. the old humidity sensor). Needs most of the day's data present.
    for i, name in ((3, "outTemp"), (4, "outHumidity")):
        vals = [r[i] for r in rows if r[i] is not None]
        if len(vals) >= MIN_RECORDS and max(vals) - min(vals) < 0.5:
            problems.append(f"{name} stuck at {vals[0]:.0f} all day")
        elif len(rows) - len(vals) > len(rows) // 2:
            problems.append(f"{name} missing in {len(rows) - len(vals)} records")


def consistency(rows):
    """Readings in the same record that cannot all be true. One summary line
    per kind (count + first time), so a bad sensor doesn't flood the alert.
    Rain at low humidity catches fake rain (Dec 3 2026: 1.28in at 24%) and a
    failing humidity sensor (it read 0-30% in rain through 2025-2026)."""
    found = {}

    def note(kind, ts):
        n, first = found.get(kind, (0, ts))
        found[kind] = (n + 1, first)

    for ts, rain, _, temp, hum, _, gust, dew, speed in rows:
        if rain and hum is not None and hum < RAIN_MIN_HUMIDITY:
            note(f"rain at humidity < {RAIN_MIN_HUMIDITY}%", ts)
        if None not in (dew, temp) and dew > temp + DEW_OVER_TEMP:
            note("dewpoint above outTemp", ts)
        if None not in (gust, speed) and gust < speed - GUST_UNDER_SPEED:
            note("windGust below windSpeed", ts)
    for kind, (n, first) in found.items():
        problems.append(f"{kind} in {n} record{'s' if n > 1 else ''} (first {hhmm(first)})")


try:
    main()
except Exception as e:  # never leave Zabbix with no value
    problems = [f"audit error: {e}"]

if not problems:
    print("OK")
else:
    # keep the text short; Zabbix shows it in the alert
    extra = len(problems) - 5
    text = "; ".join(problems[:5])
    if extra > 0:
        text += f"; +{extra} more"
    print(text)
sys.exit(0)
