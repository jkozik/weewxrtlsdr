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

## Install

```bash
cd ~/projects/weewxrtlsdr/zabbix
sudo cp scripts/weewxrtlsdr_*.py /etc/zabbix/scripts/
sudo cp weewxrtlsdr.conf /etc/zabbix/zabbix_agentd.d/
sudo systemctl restart zabbix-agent
for k in 'weewxrtlsdr.archive[age]' 'weewxrtlsdr.archive[outtemp]' \
         weewxrtlsdr.divumwx.health 'weewxrtlsdr.webcam.age[net]' \
         'weewxrtlsdr.container.health[weewx-rtldavis]'; do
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
