# weewxrtlsdr

<img width="1659" height="939" alt="image" src="https://github.com/user-attachments/assets/58aec354-f720-48a7-9659-c5018d8d3a63" />


I have a good old Davis Vantage Pro2 weather station.  It has been working great for years.  It serves [NapervilleWeather.com](https://NapervilleWeather.com). I want to retire:  the [Davis Envoy receiver](https://www.davisinstruments.com/products/wireless-weather-envoy?gad_source=1&gad_campaignid=270431645&gbraid=0AAAAADiof7Mmtgt6YCyhGQCfyq5q-Mmqx&gclid=CjwKCAjw0LzWBhBOEiwAKQd0cAsHRdru3xO5j2Ybs5SiEXy0WhCFt_qcLHTsZBrAyJnY1ZBMQHOCzRoCJtkQAvD_BwE) with the RTL-SDR.COM dongle and the [Cumulus Windows 10 software](https://www.cumuluswiki.org/a/About_Cumulus) with the Weewx weather application. 

Above is the target architecture.  I plug a [RTL-SDR.COM](https://www.amazon.com/s?k=rtl+-+sdr&hvadid=694262491571&hvdev=c&hvexpln=67&hvlocphy=9021701&hvnetw=g&hvocijid=4284003291645549062--&hvqmt=e&hvrand=4284003291645549062&hvtargid=kwd-302602789869&hydadcr=13584_13388478&mcid=1299fef0be0c37399eb7e79df975d1fc&tag=googhydr-20&ref=pd_sl_7kmj3vvegp_e_p67) dongle into my Dell R330 server, I run [Weewx](https://weewx.com/) in an Ubuntu VM, I get indoor temperature, humidity and pressure data from an [M5 Stack's](https://www.amazon.com/M5Stack-M5StickC-Development-mounting-Accessories/dp/B0D6LF4GJL) [ENV-III](https://www.amazon.com/M5Stack-Temperature-Humidity-Pressure-QMP6988/dp/B0FNNGJ7QJ/ref=sr_1_1?crid=Q5HQ68Y9XAYO&dib=eyJ2IjoiMSJ9.AVYhxiB8dqJIaopL01jR4VMU4JRUd4ByEVE-23LbUnRjf4bBvq5Dq6YjgY-s-ljkGB3b_jfoPP72RxCMzqYjmFgaoIpZHBLPqVwnJzIGWP8.EchkyoI9fC2LjRI0iV5YGnY2TB0J_h4GIo2_elgx6Xk&dib_tag=se&keywords=ENV-3+sensor&qid=1792002036&s=electronics&sprefix=env-3+sensor%2Celectronics%2C129&sr=1-1) sensor pack over a [mosquito](https://mosquitto.org/)-based [MQTT](https://mqtt.org/) server.  

The Weewx software collects the weather data, keeps it in a [SQLite](https://www.sqlite.org/) database.  Periodically it generates reports.  The reports are formated for an [NGINX](https://nginx.org/) server, at [weewxrtlsdr.kozik.net](https://weewxrtlsdr.kozik.net/)
and also by using the [weewx-saratoga](https://github.com/ktrue/weewx-saratoga) extension it ftp's realtime reports, graphs and historical records to a container that runs the website [NapervilleWeather.com](https://napervilleweather.com/index.php) by using [Ken True's Saratoga Weather website template](https://saratoga-weather.org/scripts.php)s. 

The table below summarizes the Ins/Outs:

| Link | What | Where configured |
|---|---|---|
| Radio | Davis ISS, channel 1, US band → `rtldavis` | `weewx.conf` `[Rtldavis]` |
| MQTT | `m5-env3/sensor/indoor_{temperature,humidity,pressure}/state` → inTemp, inHumidity, pressure | `weewx.conf` `[MQTTSubscribeService]`; broker = mosquitto container :1883 |
| FTP | clientraw.txt, NOAA reports, PNGs → `192.168.100.208:30421` | `weewx.conf` `[[FTP]]` |
| Web | local preview on :8080 | `docker-compose.yml` nginx |
| Web (DivumWX) | DivumWX dashboard on :8088 → [new.napervilleweather.net](https://new.napervilleweather.net/) via a Cloudflare reverse proxy | `docker-compose.yml` nginx-divumwx; `weewx.conf` `[[DivumWXReport]]` |
| Uploads | Weather Underground **KILNAPER7** and PWSweather **NAPERVILLE** every archive record (5 min), CWOP/APRS **CW7164** every 10 min (WeeWX's CWOP default). Took over from Cumulus on 2026-12-04. Check CWOP at [findu](http://www.findu.com/cgi-bin/wxpage.cgi?CW7164). | `weewx.conf` `[StdRESTful]` `[[Wunderground]]`, `[[PWSweather]]`, `[[CWOP]]` |
| Webcam | `fixed2.jpg` from 192.168.100.153 over a read-only NFS mount → DivumWX webcam card and timelapse | host `/etc/fstab`; `docker-compose.yml`; `weewx.conf` `[DivumWXCards]`, `[Timelapse]` |

This is just a piece of an end-to-end solution
- The M5Stick-ENV3 is setup and programmed separately.  With source code stored in a future repository.
- The NapervilleWeather.com website is programmed in a different repository.


The weewx container has four outputs from the one station:
- A normal weewx `Seasons`-skin website (this repo's own nginx container).
- A Cumulus-compatible realtime/graph/NOAA feed (`weewx-saratoga` extension),
  delivered by FTP to an external website that renders it with the Saratoga
  Weather Templates.
- `gauge-data.txt` (a dedicated `SteelSeriesGauge` skin) for that same
  external site's SteelSeries gauges page — a separate file/format from
  `clientraw.txt`, using the gauge package's own upstream weewx template
  rather than a third-party extension.
- Uploads to Weather Underground (KILNAPER7), PWSweather (NAPERVILLE) and
  CWOP/APRS (CW7164), using WeeWX's built-in `[StdRESTful]` uploaders. Cumulus
  did this until 2026-12-04, and its uploads are now turned off so each
  station gets only one feed.

Indoor temperature/humidity/pressure — which the RF decode can never provide,
since those come from the console's own onboard sensors, not the ISS
transmission — come from a separate M5StickC PLUS2 + M5Stack ENV III Unit
(SHT30 + QMP6988) running ESPHome, publishing over MQTT to a `mosquitto`
container bundled in this repo's `docker-compose.yml`. weewx's
`MQTTSubscribeService` (`weewx-mqtt/subscribe` extension) subscribes and
merges the three values into every LOOP packet.

This repository creates three containers
- Weewx.  The main weather software plus extentions
- Nginx.  The Weewx software generate weather graphes.  This nginx container serves them.
- Mosquito.  A generic MQTT server.  This brings T/H/P indoor weather data to the Weewx application.
- Nginx-divumwx.  Serves the [DivumWX](https://github.com/Millardiang/weewx-divumwx) dashboard on port 8088. See [The DivumWX dashboard](#the-divumwx-dashboard-newnapervilleweathernet).

There's also a backup script that very nicely backs up the installation and database and sends a tar file to an external NAS.

The database isn't just the RF data from September 2026 onward: the station's history from Cumulus (September 2017 to September 2026) was cleaned up and imported into it. See [Importing the Cumulus history](#importing-the-cumulus-history-2017-2026).

## Background on how weewx uses the RTL-SDR to decode the Vantage Pro2 RF signal

A Davis Vantage Pro2 has no "data port" on the outdoor unit. The ISS (Integrated
Sensor Suite) just broadcasts a short radio packet about every 2.5 seconds in the
915 MHz band, hopping between 51 frequencies in a fixed pattern so it doesn't sit
on one channel. Normally only Davis hardware (a console or an [Envoy](https://www.davisinstruments.com/products/wireless-weather-envoy?variant=39617694498977&country=US&currency=USD&utm_medium=product_sync&utm_source=google&utm_content=sag_organic&utm_campaign=sag_organic&gad_source=1&gad_campaignid=22288934145&gbraid=0AAAAADiof7MiQ1gZQZzfAPBlquInYB1Su&gclid=CjwKCAjw0LzWBhBOEiwAKQd0cPFJ-h__P3AafskidOSkV7Vg2JjJg5lwKgZxSaUVBomr7CV4GcCzWRoCBGwQAvD_BwE)) knows how to
follow that hopping and read the packets.

The creative part of this project is replacing that purpose-built receiver with a
~$30 RTL-SDR.COM dongle, a TV-tuner chip that software can retune to almost any
frequency, and doing the receiver's job in software. `rtldavis` tunes the dongle,
follows the ISS's hop sequence, demodulates the raw radio signal into bits, checks
each packet's CRC, and prints the good ones. The `weewx-rtldavis` driver runs
`rtldavis` inside the weewx container, reads that output, and turns the bytes into
weather values. Each packet carries wind speed and direction plus one other sensor
(temperature, humidity, rain, solar, UV, battery) in rotation. weewx stores them
like any other station. All of this rests on years of community work
reverse-engineering the Davis protocol; see [Credits](#credits).

```
   Davis ISS                RTL-SDR dongle             weewx-rtldavis container
 (outdoor sensors)          (USB stick)
 ┌──────────────┐  radio   ┌──────────────┐   USB    ┌──────────────────────────┐
 │ wind, temp,  │ ~~~~~~~> │ TV-tuner     │ ───────> │ librtlsdr                │
 │ humidity,    │ 915 MHz  │ chip, tuned  │   raw    │   talks to the dongle    │
 │ rain, solar, │ 51-chan  │ by software  │ samples  │            │             │
 │ UV, battery  │ hopping  │              │          │            ▼             │
 └──────────────┘  ~2.5 s  └──────────────┘          │ rtldavis                 │
                                                     │   follow the hops,       │
                                                     │   demodulate, check CRC  │
                                                     │            │             │
                                                     │            ▼             │
                                                     │ weewx-rtldavis driver    │
                                                     │   bytes → weather values │
                                                     │            │             │
                                                     │            ▼             │
                                                     │ weewx                    │
                                                     │   store, graph, report   │
                                                     └──────────────────────────┘
```

## Background on how indoor temp/hum/pres is collected using M5StickC

The RTL-SDR only hears the outdoor ISS. Indoor temperature, indoor humidity and
barometric pressure never went over the radio: the Davis Envoy measured them with
its own built-in sensors. Retiring the Envoy means losing those three readings,
including the station's only barometer, so something else has to measure them.

That something is a tiny ESP32 computer, an M5StickC PLUS2, with an M5Stack ENV III
sensor unit plugged into it (an SHT30 for temperature and humidity, a QMP6988 for
pressure). It runs a small firmware built with [ESPHome](https://esphome.io/): every
30 seconds it reads the sensors and publishes the values over WiFi to an MQTT broker.

MQTT works like a bulletin board. A publisher posts short messages under a named
**topic**, which looks like a file path. The **broker** (the `mosquitto` container
here) holds the latest message for each topic and forwards it to every
**subscriber** that asked for that topic. The sensor and weewx never talk to each
other directly, so either one can restart without breaking the other. To the
software, each message is just a topic name plus a plain-text value:

```
m5-env3/sensor/indoor_temperature/state   22.9      (°C)
m5-env3/sensor/indoor_humidity/state      64.4      (%)
m5-env3/sensor/indoor_pressure/state      992.3     (hPa)
```

On the weewx side, the `MQTTSubscribeService` extension subscribes to those three
topics, keeps the latest value of each, and adds them to every packet coming from
the radio as `inTemp`, `inHumidity` and `pressure`. From then on weewx treats them
like readings from a real Davis console. It also converts the raw station pressure
into the sea-level barometer reading shown on the website.

```
  M5StickC PLUS2 + ENV III        mosquitto container          weewx container
  (indoors, on WiFi)              (MQTT broker)
 ┌───────────────────────┐       ┌─────────────────┐       ┌─────────────────────────┐
 │ SHT30:   temp, hum    │       │                 │       │ MQTTSubscribeService    │
 │ QMP6988: pressure     │ ────> │  holds topics,  │ ────> │   keeps latest values,  │
 │                       │publish│  forwards each  │deliver│   adds them to every    │
 │ ESPHome firmware:     │       │  message to     │       │   LOOP packet           │
 │   every 30 s, read    │       │  subscribers    │       │            │            │
 │   sensors, publish    │       │                 │       │            ▼            │
 └───────────────────────┘       └─────────────────┘       │ weewx: inTemp,          │
                                                           │   inHumidity, pressure  │
                                                           └─────────────────────────┘
```

## Importing the Cumulus history (2017-2026)

Before this project, the same Vantage Pro2 was logged by Cumulus 1.9.4 on a
Windows 10 VM, through the Davis Envoy, since September 2017. On 2026-11-10 that
history was imported into this repo's database, so the graphs, statistics and
NOAA reports go back to 2017. The database now holds about 462,600 Cumulus
records (10-minute interval) followed by the RF records (5-minute interval) from
2026-09-16 12:30 CST onward. Mixing intervals is fine: every weewx record stores
its own `interval`, and weewx uses it when summing rain or averaging.

The files are in [`cumulus-import/`](cumulus-import/):

| File | What it does |
|---|---|
| `clean_cumulus.py` | Reads the Cumulus monthly logs (`MMMyylog.txt`), fixes the problems below, writes cleaned copies plus a per-month `report.csv` and a `daily_rain.csv` |
| `cumulus.conf` | `weectl import` config for the cleaned logs (°F, inHg, inch, mph, 10-minute interval) |
| `verify_trial.py` | Checks an imported database: RF records unchanged, daily rain and high/low compared with Cumulus's own `dayfile.txt` |

### What was wrong with the Cumulus logs

Weather history from a station that has run for nine years has some damage, and
importing the logs as they were would have put that damage into weewx:

- **Two copies of every reading.** From late 2017 almost every 10-minute
  timestamp appears twice with different values: about 371,000 extra rows. One
  copy is live; the other repeats a reading Cumulus already logged at an earlier
  time, and only updates every few hours. Neither the first nor the second row
  is reliably the good one. The script spots the repeated copy because it
  matches an earlier row field for field, and keeps the other one.
- **Rain totals that disagree.** The two copies keep different "rain today"
  totals (for example 0.28" vs 0.44" on the same morning), but both agree on the
  station's rain counter. So rain is rebuilt from the counter instead. Details:
  the 00:00 record still belongs to the previous day; Cumulus resets the counter
  each January; and rain that fell during a logging gap spanning midnight is
  dropped, since there's no telling which day it fell on (for example 3-12 July
  2023, when Cumulus wasn't running). The result matches Cumulus's daily totals
  exactly on about 3,230 of 3,245 days. On most of the remaining days,
  weewx.kozik.net (a separate station) agrees with the rebuilt figure, not with
  Cumulus.
- **Outdoor transmitter dropouts.** When the ISS's solar panel or battery
  failed, the console kept repeating its last outdoor reading for hours while its
  own barometer and indoor sensors carried on. An hour or more of identical
  temperature, humidity, wind, gust, wind direction and solar readings is
  blanked, keeping only the first row.
- **158°F temperatures** (the Davis "no sensor data" value): blanked, along with
  humidity and everything calculated from them.
- **Outdoor humidity of 1%**, increasingly common from September 2025: the
  outdoor temperature/humidity sensor is failing when it gets wet (mostly late
  night and early morning). Humidity, dew point, heat index and apparent
  temperature are blanked for those rows.
- **Dead anemometer** (most of July 2025 to January 2026): wind is blanked on
  days where every reading has zero gust, rather than recording months of calm.
- **A block of zero bytes** in `Mar21log.txt` from a crash, about 36 hours with
  no data.

Two things can't be recovered: one copy of the repeated 1-2 AM hour each
November (the clock change), and rain during multi-day logging gaps.

### How it was imported

1. Copy `C:\Cumulus\data` from the Windows VM to this host. Run from the VM:
   `scp -r C:\Cumulus\data jkozik@192.168.100.174:/home/jkozik/cumulus-import/`
2. Run `clean_cumulus.py`. It never modifies the original logs. `CUTOFF` is the
   first RF record, so the two sources don't overlap. It is **local time**; this
   host's clock is UTC.
3. Back up the database, then do a trial import into a copy, in a throwaway
   container that only mounts the copy and the cleaned logs:
   ```
   docker run --rm --entrypoint /opt/venv/bin/weectl -e TZ=America/Chicago \
     -v $PWD/trial:/trial -v $PWD/clean:/cumulus:ro \
     -v ~/projects/weewxrtlsdr/data/bin:/trial/bin:ro \
     weewxrtlsdr-weewx import --config=/trial/weewx.conf \
     --import-config=/trial/cumulus.conf --no-prompt
   ```
   `trial/weewx.conf` is a copy of the live config with `SQLITE_ROOT = /trial`.
   The import took about 2 hours for 462,000 records, so run it detached
   (`docker run -d`) if the session might end.
4. Check the copy with `verify_trial.py`.
5. Stop weewx, add the RF records recorded since the trial copy was made, then
   swap the copy in as `data/archive/weewx.sdb` and start weewx. Delete
   `public_html/NOAA/NOAA-2026-09.txt` first: weewx only writes a past month's
   NOAA report when the file is missing, so the partial September report would
   otherwise stay. The other past months appear on the next report cycle.

Gotchas:

- **weewx 5.1's Cumulus importer calls indoor temperature `curr_in_temp`**
  (two r's), but its own example config says `cur_in_temp`. With the example's
  spelling, every record gets a blank indoor temperature, with only a warning.
- **`TZ=America/Chicago` is required.** Cumulus timestamps are local time, and
  without it the container reads them as UTC.
- **Mount `data/bin` for the importer's last step.** Without it, calculating
  missing values fails with `No module named 'user'` after all the records are
  in. `weectl database calc-missing` can be rerun on its own.

## The DivumWX dashboard (new.napervilleweather.net)

The old napervilleweather.net site runs Ken True's CU-HWS template (the
Cumulus version of the Weather34 "Home Weather Station" design). Its modern
successor for weewx is [DivumWX](https://github.com/Millardiang/weewx-divumwx)
by Ian Millard, who earlier ported Weather34 to weewx. It now runs here alongside the existing
outputs, with the goal of retiring the old Weather34 site.

| What | Where |
|---|---|
| DivumWX version | 2.2.1 (needs WeeWX 5.4 or later; this stack runs 5.5) |
| Web folder | `data/divumwx/` (generated, git-ignored), served by the `nginx-divumwx` container on **:8088** |
| Public URL | https://new.napervilleweather.net/ (Cloudflare reverse proxy → this host's :8088) |
| Its own databases | `data/archive/divumwx_extras.sdb` (sunshine, VPD, air quality, pollen, ...) and `data/archive/divumwx_boltek.sdb` (Boltek lightning sensor log; all zeros here, since there's no Boltek). It never changes `weewx.sdb`. See [The extra databases](#the-extra-databases-read-before-any-upgrade). |
| Python packages | `skyfield`, `requests` (and `ffmpeg` for the timelapse), installed in the `Dockerfile` |
| External data (no keys) | Open-Meteo forecast and air quality, aviationweather.gov METAR (**KORD**), EMSC earthquakes, NOAA space weather |
| Weather alerts | OpenWeatherMap One Call 3.0 ("One Call by Call" plan, free up to 1,000 calls a day; DivumWX uses 48). The key is `[WeatherAPI][[Alerts]] app_id` in `weewx.conf`. |
| Webcam | `fixed2.jpg` from 192.168.100.153 (refreshed every 10 minutes), card mode `daylight` |
| Timelapse | `data/divumwx/webcam-timelapse/`: 5 videos (day, week, month, year, all-time), one frame appended per capture with `ffmpeg`. About 100 MB at steady state, growing about 30 MB a year (all-time video). Excluded from the weekly backup because it rebuilds itself. |

### Why the web folder is outside public_html

Everything in `data/public_html` is FTP'd to napervilleweather.com by the
weewx FTP report. DivumWX's installer normally puts its site at
`<StdReport HTML_ROOT>/divumwx`, i.e. inside `public_html`, which would push
about 17 MB plus constantly changing JSON to the old site's server. So it
lives in `data/divumwx/` instead, served only by `nginx-divumwx`.

### How it was installed (and how to update it)

DivumWX's installer asks questions interactively and works out its web
folder from `[StdReport] HTML_ROOT`. To install or update it:

1. Back up `data/weewx.conf` and all of `data/archive/` (see
   [The extra databases](#the-extra-databases-read-before-any-upgrade)), then
   `docker compose stop weewx`.
2. **Temporarily** set `[StdReport] HTML_ROOT = divumwx` in `data/weewx.conf`
   (the installer then uses `/data/divumwx`). Forgetting this on an update
   sends the updated files into `public_html/divumwx`.
3. Run the installer in a throwaway container from the same image:
   ```
   docker run --rm -it -v $PWD/data:/data -v /path/to/zips:/pkgs:ro \
     --entrypoint weectl weewxrtlsdr-weewx:latest \
     extension install /pkgs/<zip> --config /data/weewx.conf
   ```
   Answers used here: language `en`; warnings `openweather` + the app_id;
   ICAO `KORD`; Northern Hemisphere `y`, England `n`, UK `n`; rain sensor
   `tipping`; optional cards: solar radiation, UV, VPD and ET yes,
   everything else no. Defaults for the rest. On an update every prompt
   defaults to the current setting.
4. Set `[StdReport] HTML_ROOT` back to `public_html`.
5. `docker compose up -d`.

Gotchas:

- **The 2.2.1 release zip doesn't install fresh.** It accidentally contains
  `divumwx_update.json`, so the installer treats it as an update package
  and refuses ("doesn't appear to be installed"). Install the full **2.2.0**
  zip (`https://github.com/Millardiang/weewx-divumwx/archive/refs/tags/ver.2.2.0.zip`),
  then the release asset `divumwx-update-2.2.0-to-2.2.1.zip`. Later updates
  use each release's `divumwx-update-X-to-Y.zip`, with step 2 above.
- After a fresh install, set `site_root = /data/divumwx` in `[Timelapse]`
  and `[BoltekLightning]`. Both resolve relative to `[StdReport] HTML_ROOT`,
  which is `public_html` again once step 4 is done.
- The webcam and timelapse settings were set by hand after the install:
  `[DivumWXCards]` `cardWebcam` in `enabled_cards`, `webcam_title`,
  `webcam_image = webcam/fixed2.jpg`, `webcam_mode = daylight`,
  `webcam_count = 1`; `[Timelapse]` `source_image = webcam/fixed2.jpg`,
  `capture_interval = 600` (the camera only changes every 10 minutes),
  `week_interval = 1800`.
- The installer changes `[StdWXCalculate]` `ET` from `prefer_hardware` to
  `software`. That makes no difference here, since the RF decode has no
  hardware ET.
- If OpenWeatherMap rejects the key, the error line in the weewx log
  includes the full request URL, key and all (the log is local only).
- AuroraWatch (a UK service) is turned on by default for the Northern
  Hemisphere. It is harmless but of no use in Illinois.
- `weectl extension uninstall divumwx` doesn't undo its `weewx.conf`
  sections. To back out, restore the `weewx.conf` backup from step 1 and
  restart. `weewx.sdb` is never touched.

### The extra databases (read before any upgrade)

`data/archive/` holds **four** SQLite databases, not just `weewx.sdb`:

| Database | Written by | What's in it |
|---|---|---|
| `weewx.sdb` | WeeWX | The station archive (2017 to now) |
| `weewxwd.sdb` | weewx-saratoga (WD) extension | Extra observations for the Saratoga site |
| `divumwx_extras.sdb` | DivumWX | Pollen, cloud cover, air density, VPD, sunshine, ... since 2026-11-12. Comes from Open-Meteo and **can't be backfilled**. |
| `divumwx_boltek.sdb` | DivumWX | Boltek lightning log (all zeros, no Boltek here) |

The weekly backup script snapshots all four. When upgrading WeeWX, DivumWX
or weewx-saratoga:

- Back up **all of `data/archive/`**, not just `weewx.sdb`. (For example:
  `cp -a data/archive ~/cumulus-import/backup/archive.pre-<upgrade>-<date>`
  with the weewx container stopped.)
- An upgrade can change the schema of any of them (DivumWX and weewxwd add
  their own columns). To back out, restore the whole set together, along
  with `weewx.conf`, so they stay consistent with each other.
- If an upgrade adds a new database to `data/archive/`, add it to the
  `for DB in ...` loop in `weewxrtlsdrbck.sh` and to the restore list under
  [Recreating this from scratch](#recreating-this-from-scratch).
- `weewx.sdb` itself didn't change schema going from WeeWX 5.1 to 5.5.

### The webcam

The webcam images are written on 192.168.100.153 (a scheduled `wget` from
the cameras) into a folder that host already exports over NFS to
192.168.100.0/24. This host mounts it read-only:

```
sudo apt install nfs-common
sudo mkdir -p /mnt/nwcom
echo '192.168.100.153:/home/nfs/weather-stations/nwcom/public_html  /mnt/nwcom  nfs  ro,soft,timeo=50,retrans=3,_netdev,nofail  0  0' | sudo tee -a /etc/fstab
sudo mount /mnt/nwcom
```

`nofail` keeps a boot from hanging if 192.168.100.153 is down (the webcam
image is then simply missing), and `soft` makes reads fail quickly instead
of freezing if it goes away later. `docker-compose.yml` bind-mounts
`/mnt/nwcom/webcam` read-only into the weewx container (at
`/data/divumwx/webcam`, for the timelapse) and into `nginx-divumwx` (at
`/webcam`, for the card). If the NFS mount comes back after the containers
started, restart them so they see it.

The camera folder also holds test images and a `wget` log (which shows the
camera's internal IP), so `nginx-divumwx` uses its own config,
`nginx-divumwx/default.conf`: the stock nginx default plus a `/webcam/`
rule that serves only `fixed2.jpg` and returns 404 for everything else.
To switch cameras, add the new file name there as well as in `weewx.conf`
(`webcam_image`, `[Timelapse] source_image`), then
`docker compose up -d nginx-divumwx`.

## Publishing to MQTT for the Tab5 dashboard

`data/bin/user/tab5mqtt.py` (added 2026-12-05) publishes current conditions every
10 s to the same `mosquitto` broker, for an M5Stack Tab5 wall dashboard built
with ESPHome in a separate repo, [jkozik/esphome](https://github.com/jkozik/esphome).
It only publishes: it never changes LOOP packets, archive records or the
database, and it catches its own errors, so if it fails only the Tab5 feed stops.

```
 weewx-rtldavis                         mosquitto-weewxrtlsdr :1883        M5Stack Tab5
 ┌────────────────────────┐  publish    ┌──────────────────────┐  sub   ┌──────────────┐
 │ LOOP packets ─┐        │ every 10 s  │ weather/outTemp      │ ─────► │ big temp,    │
 │ archive DB ───┼► tab5mqtt ─────────► │ weather/dayRain ...  │        │ big rain ... │
 └───────────────┴────────┘  retained   └──────────────────────┘        └──────────────┘
```

All topics are retained, so a subscriber gets current values as soon as it
connects. Values are plain numbers in US units:

| Topic | Value |
|---|---|
| `weather/outTemp`, `weather/inTemp` | °F (inTemp comes from m5-env3, merged in by MQTTSubscribe) |
| `weather/outHumidity` | % |
| `weather/windSpeed`, `weather/windGust` | mph |
| `weather/windDir` | degrees (empty until the wind first has a direction) |
| `weather/barometer` | inHg (LOOP packets carry none here, so this comes from the latest archive record) |
| `weather/barometerTrend` | inHg change over 3 h (from archive records) |
| `weather/rainRate` | in/hr |
| `weather/dayRain` | in since local midnight = archive SUM(rain) today + LOOP rain since the last record |
| `weather/dateTime` | epoch seconds of the newest LOOP packet |
| `weather/loop` | everything above as one JSON object |
| `weather/status` | `online` / `offline` (MQTT last will) |

To check it from the VM, run
`docker exec mosquitto-weewxrtlsdr mosquitto_sub -v -t 'weather/#'`. From a
laptop, use MQTT Explorer connected to 192.168.100.174:1883 with no username.

**To back it out:** in `data/weewx.conf`, set `[Tab5MQTT] enable = false` or
remove `user.tab5mqtt.Tab5MQTT` from `report_services`, then run
`docker restart weewx-rtldavis`. The pre-change config is saved as
`data/weewx.conf.20261205204927`. Old retained topics stay on the broker until
cleared, e.g. `mosquitto_pub -r -n -t weather/outTemp`.

## Recreating this from scratch

### 1. Host prerequisites (outside Docker — not covered by this repo)

These have to be redone by hand on any new host; nothing here is portable
automatically.

- **RTL-SDR dongle visible to the host.** If it's passed through from a
  hypervisor (USB passthrough to a VM, etc.), that's configured outside this
  repo entirely. Verify: `lsusb | grep 0bda:2838` (or your dongle's ID).
- **Blacklist the DVB kernel modules** that otherwise claim the dongle before
  `librtlsdr` can:
  ```
  sudo tee /etc/modprobe.d/blacklist-rtlsdr-dvb.conf <<'EOF'
  blacklist dvb_usb_rtl28xxu
  blacklist rtl2832_sdr
  EOF
  sudo update-initramfs -u
  sudo reboot
  ```
  Verify after reboot: `lsmod | grep -iE 'dvb|rtl2832'` prints nothing.
- **udev rule + group access**, so the container can open the device
  unprivileged. `steve-m/librtlsdr`'s udev rule sets the device node to
  `root:plugdev`, mode `660`:
  ```
  sudo cp <a librtlsdr build's> /etc/udev/rules.d/rtl-sdr.rules /etc/udev/rules.d/
  sudo udevadm control --reload-rules && sudo udevadm trigger
  getent group plugdev   # note the gid
  ```
  `docker-compose.yml`'s `group_add: ["46"]` hardcodes **this host's**
  `plugdev` gid — check `getent group plugdev` on the new host and update
  that number, it is not portable as-is.
- Both of the above need a real TTY for the `sudo` password — they can't run
  from an unattended script.
- **NFS mount for the webcam** (only if you want the DivumWX webcam): see
  [The webcam](#the-webcam). Without it, Docker creates an empty
  `/mnt/nwcom/webcam` and the webcam card just shows no image.
- **Cloudflare**: point new.napervilleweather.net at the new host's port
  8088.

### 2. Configure secrets and bring up the stack

```
git clone <this repo> && cd weewxrtlsdr
cp data/weewx.conf.example data/weewx.conf
# edit data/weewx.conf: [[FTP]] password = ... and
#   [WeatherAPI][[Alerts]] app_id = ... and
#   [StdRESTful] [[Wunderground]] / [[PWSweather]] password, [[CWOP]] passcode
#   (see "Secrets" below)
# restore data/archive/*.sdb and data/divumwx/ from a backup tarball (below)
docker compose up -d --build
```

`librtlsdr` and `rtldavis` are compiled from source in the `Dockerfile`'s
multi-stage build — no separate host-side build step. The `weewx-saratoga`
extension's files and its `weewx.conf` additions are already baked into
`data/bin/user/` and `data/weewx.conf.example` (tracked in git), so there's
no `weectl extension install` step to re-run on a fresh clone — copying the
example config and building is enough.

DivumWX is the exception, partly. Its code (`data/bin/user/divumwx*.py`,
`data/skins/DivumWX/`) and its `weewx.conf` sections are tracked, but its
web folder `data/divumwx/` (about 17 MB, copied in by its installer) is
git-ignored. On a new host, either restore `data/divumwx/` from the weekly
backup tarball (it's under `project/data/divumwx/`), or re-run the
installer as described in [How it was installed](#how-it-was-installed-and-how-to-update-it).
The databases are not in git either: restore `weewx.sdb`, `weewxwd.sdb`,
`divumwx_extras.sdb` and `divumwx_boltek.sdb` from the tarball's `db/` folder into `data/archive/`.
Without them weewx starts with empty databases (and DivumWX's history
starts over).

### 3. Verify

- `docker compose logs weewx` — LOOP packets should show real decoded values
  (`outTemp`, `windDir`, etc.) within a few minutes; the RF sync-up takes a
  little while.
- `curl -I localhost:8080` — the local `Seasons` site.
- `curl -I localhost:8088` — the DivumWX dashboard; `docker compose logs weewx | grep -i divumwx` for its services and report.
- `docker compose logs weewx | grep ftpgenerator` — the FTP push to the
  external site succeeding, at the archive interval (5 min by default).
- `docker compose logs weewx | grep restx` — at startup, "Data for station
  ... will be posted" for Wunderground-PWS, PWSWeather and CWOP. After that,
  "Published record" every 5 minutes for Wunderground and PWSweather, and
  every 10 minutes for CWOP. For Wunderground and PWSweather that means the
  site accepted the upload. CWOP never acknowledges a packet, so for CWOP it
  only means the packet was sent. To confirm CWOP received it, use findu
  (plain `http://`, since findu's https certificate is broken):
  - [Current conditions](http://www.findu.com/cgi-bin/wxpage.cgi?CW7164):
    the latest readings and "last report received N minutes ago".
  - [Raw CWOP packets](http://www.findu.com/cgi-bin/rawwx.cgi?call=CW7164):
    every packet from the last 24 hours. weewx's packets end in
    `.weewx-<version>-Rtldavis`.

  The wxqa.com "CWOP members" page lags by hours, so don't use it to check
  whether packets are arriving.
- `docker compose logs weewx | grep mqttsubscribe` — confirms the MQTT
  connection/subscriptions; `inTemp`/`inHumidity`/`pressure` should show real
  values in LOOP packets once the indoor sensor is flashed and publishing
  (see "Indoor sensor hardware" below — it's separate hardware, not
  something `docker compose up` alone provides).

## Secrets

`data/weewx.conf` is git-ignored (it's the live config, holds a real FTP
password, the OpenWeatherMap key for DivumWX's alerts, and the upload
credentials). `data/weewx.conf.example` is the tracked template, with
`password = replace_me`, `passcode = replace_me` and `app_id = replace_me`.
The upload credentials are:

- **Wunderground**: `password` is the 8-character *station key* from
  wunderground.com/member/devices. It is not the account login password,
  which WU no longer accepts for uploads.
- **PWSweather**: `password` is the PWSweather station password (or API key).
- **CWOP**: `passcode` is `-1` for a CW station with no ham licence.

Station IDs are public, so they stay in the example file.

This is the same "example file, gitignored real
file" pattern as `.env`/`.env.example`, just applied to weewx's single
monolithic config file since weewx has no native env-var substitution. When
weewx.conf changes in a way worth keeping (a new report stanza, a driver
tweak), copy the change into `weewx.conf.example` too, with any credential
redacted back to `replace_me`.

## Indoor sensor hardware (outside this repo)

Not reproduced by `docker compose` at all — a physical **M5StickC PLUS2**
(ESP32 host) + **M5Stack ENV III Unit** (SHT30 + QMP6988, connected via its
Grove cable) needs to be flashed with ESPHome and joined to the same LAN as
this host. `data/weewx.conf.example`'s `[MQTTSubscribeService]` stanza
expects it to publish plain numeric values (not JSON) to:
```
m5-env3/sensor/indoor_temperature/state   (°C)
m5-env3/sensor/indoor_humidity/state      (%)
m5-env3/sensor/indoor_pressure/state      (hPa)
```
to the bundled `mosquitto` container on port `1883`, anonymous auth. If a
replacement device ever uses different topic names, update the
`[[[<topic>]]]` section names under `[MQTTSubscribeService][[topics]]`
to match — the mapping is entirely by topic string, not device identity.

## Known gotchas

- **A new skin's `skin.conf` needs an explicit `[Generators]
  generator_list = ...` line**, or weewx silently does nothing for that
  report — no error at the default `INFO` log level, just a `DEBUG`-only
  `No generators specified for report '<name>'`. Every skin here already
  has this; it's the one thing to double check when adding a new one from
  scratch instead of copying an existing skin.conf as a starting point.
- **`MQTTSubscribeService` corrupts shared packet fields unless configured
  carefully** — the single most important gotcha in this repo, since it
  fails silently (no errors, no crashes; LOOP packets look completely
  correct) and only shows up as archive records permanently stuck at
  `None`. Its `target_data` dict always includes `usUnits` and `dateTime`
  keys, and `event.packet.update(target_data)` blindly overwrites the
  *whole packet's* copies of both — not just the fields it's actually
  merging — on every single call, whether or not there was new data for
  that topic. Both are already handled correctly in this repo's
  `data/weewx.conf.example` (`unit_system = US` + per-field `units =`
  overrides; `ignore_end_time = true`), but if you ever add a new MQTT
  topic/field and don't extend the *same* `[[topics]]` block, you can very
  easily reintroduce this. See `NOTES.md`'s 2026-09-25 entries for the full
  diagnosis.
- **`data/public_html` ownership**: if `data/` is ever wiped and recreated,
  a `docker compose up` mount-order race can let the Docker daemon create
  that directory as `root` before the `weewx` container claims it as its own
  user, breaking every report-image write with `Permission denied`. Fix:
  `docker run --rm -v "$PWD/data/public_html:/target" alpine chown 1000:1000 /target`.
- **Static skin assets need a fresh process start**: weewx only copies a
  skin's `copy_once` files (`seasons.css`, `favicon.ico`, etc.) on the very
  first report cycle after `weewxd` starts — that flag is in-memory, not
  retried. If the site ever looks unstyled, `docker compose restart weewx`
  before assuming something's actually broken (especially after fixing the
  permission issue above, which likely broke that first cycle).
- **`six`/`paho-mqtt` modules**: `weewx-saratoga`'s `rtcr.py` and
  `weewx-mqtt/subscribe`'s `mqttsubscribe.py` need `six` and `paho-mqtt`
  respectively, neither present in the base image. Already handled in the
  `Dockerfile` — the tricky part is that `felddy/weewx` points
  `PIP_TARGET`/`PYTHONPATH` at the bind-mounted `/data`, which shadows
  anything installed there at build time, so each `pip install` has to
  override both env vars to land in the venv instead. Any *other* Python
  extension added later that needs a pip dependency will hit this same
  issue — same fix applies.
- **MQTT data silently dropped**: `MQTTSubscribeService` connects and
  subscribes fine even when data never reaches a LOOP packet — watch
  `docker compose logs weewx` for `TopicManager ignoring record outside of
  interval`. `adjust_start_time`/`adjust_end_time` default to `0`, and if the
  MQTT publisher's interval is longer than the gap between `rtldavis`'s LOOP
  packets (~2-3s), messages land just outside that narrow window and get
  dropped. Already set to `60` under `[MQTTSubscribeService][[topics]]`
  (the ENV III publishes every 30s) — widen further if a slower-publishing
  sensor is ever added.
- **Mosquitto log file**: don't add a `log_dest file ...` line to
  `mosquitto/config/mosquitto.conf` without also fixing ownership —
  mosquitto drops privileges to a dedicated `mosquitto` user (uid `1883`)
  that can't write into a bind-mounted directory pre-created by a normal
  user. `log_dest stdout` (the current config) avoids the issue entirely;
  `docker logs mosquitto-weewxrtlsdr` is enough for this use case.

## Credits

- [weewx-divumwx](https://github.com/Millardiang/weewx-divumwx) — the DivumWX dashboard skin and services (GPL-3)
- [weewx](https://weewx.com/) (Tom Keffer et al.) — the core weather
  station software.
- [felddy/weewx](https://github.com/felddy/docker-weewx) — the Docker image
  this is built on.
- [steve-m/librtlsdr](https://github.com/steve-m/librtlsdr) — the RTL-SDR
  driver library.
- [lheijst/rtldavis](https://github.com/lheijst/rtldavis) (Luc Heijst,
  building on dekay's original) and
  [jpoirier/gortlsdr](https://github.com/jpoirier/gortlsdr) — decode the
  Davis ISS protocol over RF.
- [weewx-rtldavis](https://github.com/lheijst/weewx-rtldavis) — the weewx
  driver wrapping `rtldavis`.
- [weewx-saratoga](https://github.com/ktrue/weewx-saratoga) (Ken True,
  saratoga-weather.org), based on Gary Roderick's (gjr80) original
  `weewx-wd`/`weewx-realtime_clientraw`/`weewx-stackedwindrose` extensions —
  generates the Cumulus-compatible realtime/tag/graph feed.
- [Saratoga Weather Templates](https://saratoga-weather.org/wxtemplates/) —
  the PHP/AJAX website templates this feed is meant for.
- [weewx-mqtt/subscribe](https://github.com/weewx-mqtt/subscribe) (Rich Bell
  — relocated here from the now-archived `bellrichm/WeeWX-MQTTSubscribe`) —
  the `MQTTSubscribeService` that merges the indoor sensor's MQTT data into
  weewx.
- [ESPHome](https://esphome.io/) and [Eclipse Mosquitto](https://mosquitto.org/)
  — firmware and broker for the M5StickC PLUS2 + ENV III indoor sensor.
