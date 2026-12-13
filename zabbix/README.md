# Zabbix monitoring for weewxrtlsdr

Zabbix agent checks for the napervilleweather RTL-SDR station on weewx174
(192.168.100.174). They mirror the Sanibel checks in the weewxscwvue repo
(`zabbix/weewxscw.conf`). The live copies are installed under `/etc/zabbix`;
change the files here first, commit, then copy them.

| Path | What |
|---|---|
| `weewxrtlsdr.conf` | UserParameter definitions -> `/etc/zabbix/zabbix_agentd.d/` |
| `scripts/weewxrtlsdr_archive.py` | newest archive record: age in minutes, outdoor data present |
| `scripts/weewxrtlsdr_divumwx_health.py` | napervilleweather.net DivumWX dashboard through Cloudflare |
| `scripts/weewxrtlsdr_webcam_age.py` | age of the webcam image on napervilleweather.net |
| `scripts/weewxrtlsdr_audit.py` | once-a-day sanity audit of yesterday's archive data |

## Install

```bash
cd ~/projects/weewxrtlsdr/zabbix
sudo cp scripts/weewxrtlsdr_*.py /etc/zabbix/scripts/
sudo cp weewxrtlsdr.conf /etc/zabbix/zabbix_agentd.d/
sudo systemctl restart zabbix-agent
for k in 'weewxrtlsdr.archive[age]' 'weewxrtlsdr.archive[outtemp]' \
         weewxrtlsdr.divumwx.health 'weewxrtlsdr.webcam.age[net]' \
         'weewxrtlsdr.container.health[weewx-rtldavis]' \
         weewxrtlsdr.audit weewxrtlsdr.rainglitch; do
  sudo zabbix_agentd -t "$k"; done
```

The zabbix user reads `data/archive/weewx.sdb` read-only; it is in the
`jkozik` group and `/home/jkozik` has `g+x` (see weewx51 `zabbix/README.md`).

Back out: `sudo rm /etc/zabbix/zabbix_agentd.d/weewxrtlsdr.conf
/etc/zabbix/scripts/weewxrtlsdr_*.py && sudo systemctl restart zabbix-agent`.

## Keys

| Key | Value | Item interval | Trigger |
|---|---|---|---|
| `weewxrtlsdr.archive[age]` | minutes since the newest record, 999 unreadable | 5m | > 15 (5-min archive x2 + 5) |
| `weewxrtlsdr.archive[outtemp]` | 1 outdoor temp present, 0 = ISS not heard | 5m | max over 30m = 0 |
| `weewxrtlsdr.divumwx.health` | 0 ok, 1 wrong content, 2 stale, 3 unreachable | 5m, timeout 10s | two in a row > 0 |
| `weewxrtlsdr.webcam.age[net]` | minutes since fixed2.jpg Last-Modified, 999 no data | 5m, timeout 10s | see below |
| `weewxrtlsdr.container.health[<name>]` | 1 healthy, 0 not (unhealthy, starting, stopped, missing) | 5m | max over 15m = 0 |
| `weewxrtlsdr.audit` | `OK`, or a short list of what looked wrong in yesterday's data (local day) | daily at 07:30 server time (`0;h7m30`, after Chicago midnight whether the server runs UTC or Central), text, timeout 10s | value <> "OK" (Information) |
| `weewxrtlsdr.rainglitch` | rtldavis "rain counter jump ignored/resync" log lines in the last hour | 1h | > 0 (Information) |

Container names: `weewx-rtldavis`, `nginx-rtldavis`, `nginx-divumwx`,
`mosquitto-weewxrtlsdr`. Their healthchecks are in `docker-compose.yml`
(weewx: Seasons index.html < 15 min and DivumWX loop.json < 5 min old;
nginx: answers on localhost; mosquitto: process running).

The website checks take 1.5-3 s through Cloudflare, close to the agent's
default 3 s Timeout, so their items set a 10 s timeout on the Zabbix server.

The webcam image updates irregularly (10-50 min apart seen) and DivumWX
shows it in daylight only, so its trigger threshold is set from observed
history rather than copied from Sanibel (15 min, a 5-min Ring camera).

Not mirrored from Sanibel:
- reception %: rtldavis does not store `rxCheckPercent` in the archive.
- website health of a public Seasons page: Naperville has none;
  napervilleweather.com is watched by the "NapervilleWeather.com" host.
- backup age: `weewxrtlsdr.backup.age` is currently in
  `/etc/zabbix/zabbix_agentd.d/backup_age.conf` (source ~/hostconfigbck).

## Data audit and rain glitch (added 2026-12-13)

rtldavis sometimes receives a CRC-valid rain packet whose counter is exactly
64 lower. The original driver treated that as a counter wraparound and added
1.28in of fake rain (Oct 16, Nov 5, Nov 30 x9, Dec 3, Dec 13 2026; cleaned up
using weewx51 data). The patched driver ignores the jump and logs
`rain counter jump ignored`; `weewxrtlsdr.rainglitch` counts those lines.

`weewxrtlsdr.audit` checks the previous local day: 5-min rain > 0.5in, day
rain > 5in, rainRate > 10in/hr, out-of-range or jumping temperature,
humidity, barometer, gust > 80mph, fewer than 270 records, and temperature or
humidity stuck all day.

Internal-consistency checks (added 2026-12-13) flag readings in the same
record that contradict each other, one summary line per kind: rain at
humidity < 40% (with a healthy sensor, 2019-2024 rain never fell below 48%),
dew point above air temperature, gust below average wind speed. Rain at low
humidity catches both fake rain (Dec 3 2026: 1.28in at 24%) and a failing
humidity sensor (the old one read 0-30% in rain through 2025-2026). Thresholds are at the top of the script; they catch
garbage, not unusual weather. Tested on the pre-cleanup backup: it flags every
glitch day and the failing humidity sensor (readings of 0-1%) in early December.

Zabbix server (2026-12-13, host weewx174.kozik.net): items 68474 (audit) and
68475 (rainglitch), triggers 25068 / 25069, both Information, manual close. Value map "Rain glitches per hour" (0 = None) on 68475; the text audit item has none (Zabbix does not map text items).

Dead anemometer (added 2026-12-13): flags a day whose highest gust is 0, or
whose wind values are mostly missing (how the dead spells look in the
imported Cumulus history). The station is sheltered, so "mostly calm" is
normal; tuned on 2019-2026 history, where every 0-gust day fell inside a
dead spell (2025-11-02 to 2026-02-11 was the longest in weewx51).
