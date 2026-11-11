#!/usr/bin/env python3
"""Clean Cumulus 1.9.4 monthly logs before importing them into weewx.

Reads  ~/cumulus-import/data/MMMyylog.txt  (never modified)
Writes ~/cumulus-import/clean/MMMyylog.txt  (same 27-field format)
       ~/cumulus-import/clean/report.csv    (what was changed, per month)

Fixes, in order:
  1. Duplicate timestamps. From late 2017 a second, mostly frozen copy of the
     data was logged alongside the live one. A frozen row repeats, field for
     field, a row already logged at an earlier timestamp. For each timestamp
     keep a row that is not such a repeat; if that doesn't decide it, keep the
     row closest to the previously kept row. A lone row that is a repeat of an
     earlier timestamp is dropped too (the live row for that slot is missing).
  2. Outdoor temperature 158.0 F (Davis "no sensor data"), or outside -40..130:
     blank the outdoor temperature/humidity and everything derived from them.
  3. Outdoor humidity <= 1% (failing humidity sensor): blank humidity, dew
     point, heat index and apparent temperature.
  4. Outdoor transmitter signal lost: an hour or more of identical outdoor
     readings (temp, humidity, wind, gust, direction, solar) while the
     console's own barometer/indoor values change. Keep the first row of the
     run, blank outdoor values in the rest.
     Dead anemometer: on any day where every record has gust 0, blank wind.
  5. Rain: the two copies keep different "rain today" totals, but agree on the
     station's rain counter. Rebuild rain since midnight (fields 10 and 27)
     from counter increases; the 00:00 record closes the previous day.
     A counter increase across a logging gap of over an hour that spans
     midnight is dropped, since there is no telling which day it fell on.
  6. Stop before CUTOFF, where the weewxrtlsdr RF data begins.
"""

import collections
import csv
import datetime
import glob
import os

SRC = os.path.expanduser("~/cumulus-import/data")
DST = os.path.expanduser("~/cumulus-import/clean")
CUTOFF = datetime.datetime(2026, 9, 16, 12, 30)   # first weewxrtlsdr record, local time
STALE_WINDOW = datetime.timedelta(hours=24)
MAX_GAP = datetime.timedelta(hours=1)   # see fix 5

# 0-based field positions in a Cumulus 1 log line
DATE, TIME, TEMP, HUM, DEW, WSPD, WGUST, WDIR = 0, 1, 2, 3, 4, 5, 6, 7
RAINTODAY, BARO, RAINCOUNTER, INTEMP, INHUM = 9, 10, 11, 12, 13
MIDNIGHTRAIN = 26   # the field weewx's importer reads rain from
LATESTGUST, WCHILL, HEATIDX, APPTEMP, MAXSOLAR, CURBEARING = 14, 15, 16, 21, 22, 24

OUTDOOR_T_H = (TEMP, HUM, DEW, WCHILL, HEATIDX, APPTEMP)
HUM_DERIVED = (HUM, DEW, HEATIDX, APPTEMP)
WIND = (WSPD, WGUST, WDIR, LATESTGUST, CURBEARING)

UV, SOLAR = 17, 18
OUTDOOR_RUN_KEY = (TEMP, HUM, WSPD, WGUST, SOLAR, CURBEARING)
OUTDOOR_ALL = OUTDOOR_T_H + WIND + (UV, SOLAR)
FROZEN_MIN_ROWS = 6   # an hour of identical outdoor readings

MONTHS = {m: i for i, m in enumerate(
    "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), 1)}


def fingerprint(r):
    # everything except date/time and the calculated max-solar value
    return tuple(r[2:MAXSOLAR] + r[MAXSOLAR + 1:])


def num(r, i):
    try:
        return float(r[i])
    except (ValueError, IndexError):
        return None


def distance(a, b):
    """Rough difference between two rows, in 'typical 10-minute change' units."""
    d = 0.0
    for i, scale in ((TEMP, 1.0), (HUM, 3.0), (BARO, 0.01), (INTEMP, 0.5)):
        x, y = num(a, i), num(b, i)
        if x is not None and y is not None:
            d += abs(x - y) / scale
    return d


def blank_frozen_run(frozen, c):
    """Blank outdoor values in a run of repeated readings, except the first."""
    if len(frozen["rows"]) >= FROZEN_MIN_ROWS:
        c["frozen_outdoor_rows_blanked"] += len(frozen["rows"]) - 1
        for r in frozen["rows"][1:]:
            for i in OUTDOOR_ALL:
                r[i] = ""


def month_files():
    files = glob.glob(os.path.join(SRC, "[A-Z][a-z][a-z][0-9][0-9]log.txt"))
    return sorted(files, key=lambda f: (int(os.path.basename(f)[3:5]),
                                        MONTHS[os.path.basename(f)[:3]]))


def main():
    os.makedirs(DST, exist_ok=True)
    seen = {}          # fingerprint -> last timestamp it was logged at
    prev_kept = None
    report = []
    rain = {"day": None, "total": 0.0, "max": None, "low_streak": 0, "ts": None}
    daily_rain = {}
    frozen = {"key": None, "rows": []}

    for path in month_files():
        name = os.path.basename(path)
        c = collections.Counter()
        groups = collections.OrderedDict()
        with open(path, encoding="latin-1") as f:
            for line in f:
                # Mar21log.txt has a block of NUL bytes from a crash
                r = line.replace("\x00", "").strip().split(",")
                if len(r) < 27:
                    c["short_lines_dropped"] += 1
                    continue
                ts = datetime.datetime.strptime(r[DATE] + " " + r[TIME],
                                                "%d/%m/%y %H:%M")
                groups.setdefault(ts, []).append(r)
                c["rows_in"] += 1

        kept = []
        for ts in sorted(groups):
            rows = groups[ts]
            fresh = [r for r in rows
                     if not (fingerprint(r) in seen
                             and seen[fingerprint(r)] < ts
                             and ts - seen[fingerprint(r)] <= STALE_WINDOW)]
            pool = fresh or rows
            if len(rows) > 1:
                c["dup_timestamps"] += 1
                c["dup_rows_dropped"] += len(rows) - 1
            if not fresh and len(rows) == 1:
                c["lone_frozen_dropped"] += 1
                choice = None
            elif prev_kept is not None and len(pool) > 1:
                choice = min(pool, key=lambda r: distance(r, prev_kept))
            else:
                choice = pool[0]
            for r in rows:
                fp = fingerprint(r)
                if fp not in seen or seen[fp] > ts:
                    seen[fp] = ts
            if choice is None:
                continue
            if ts >= CUTOFF:
                c["after_cutoff_dropped"] += 1
                continue
            prev_kept = choice
            kept.append((ts, list(choice)))

        # bad outdoor temperature (sensor lost) and failed humidity
        for ts, r in kept:
            t = num(r, TEMP)
            if t is None or t == 158.0 or not -40 <= t <= 130:
                c["bad_temp_rows_blanked"] += 1
                for i in OUTDOOR_T_H:
                    r[i] = ""
                continue
            h = num(r, HUM)
            if h is not None and h <= 1:
                c["low_hum_rows_blanked"] += 1
                for i in HUM_DERIVED:
                    r[i] = ""

        # outdoor transmitter signal lost: the console repeats its last
        # outdoor reading while its own barometer/indoor values carry on
        for ts, r in kept:
            key = tuple(r[i] for i in OUTDOOR_RUN_KEY)
            if key == frozen["key"] and r[TEMP] != "":
                frozen["rows"].append(r)
            else:
                blank_frozen_run(frozen, c)
                frozen["key"], frozen["rows"] = key, [r]
        # (a run still open at month end is finished in the next month)

        # whole days with no wind at all: anemometer dead
        by_day = collections.defaultdict(list)
        for ts, r in kept:
            by_day[ts.date()].append(r)
        for day, rows in by_day.items():
            gusts = [num(r, WGUST) for r in rows if r[WGUST] != ""]
            if gusts and all(g == 0 for g in gusts):
                c["dead_wind_days"] += 1
                for r in rows:
                    for i in WIND:
                        r[i] = ""

        # Rebuild rain since midnight from the station's rain counter, which
        # both logging copies agree on; their own "rain today" values drift.
        # The 00:00 record closes the previous day.
        for ts, r in kept:
            counter = num(r, RAINCOUNTER)
            day = (ts - datetime.timedelta(minutes=1)).date()
            if day != rain["day"]:
                rain["day"], rain["total"] = day, 0.0
            # a gap within one day still belongs to that day's total
            after_gap = (rain["ts"] is not None
                         and (rain["ts"] - datetime.timedelta(minutes=1)).date() != day
                         and ts - rain["ts"] > MAX_GAP)
            rain["ts"] = ts
            if counter is not None:
                if rain["max"] is None or counter >= rain["max"]:
                    step = counter - rain["max"] if rain["max"] is not None else 0.0
                    rain["max"], rain["low_streak"] = counter, 0
                    if after_gap and step > 0:
                        # rain that fell while nothing was logged: unknown when
                        c["rain_after_gap_dropped"] += 1
                        step = 0.0
                    if step > 1.0:
                        c["big_rain_steps"] += 1
                    rain["total"] += step
                elif counter < rain["max"] - 1.0:
                    # counter reset, once three records in a row confirm it
                    rain["low_streak"] += 1
                    if rain["low_streak"] >= 3:
                        c["rain_counter_resets"] += 1
                        rain["max"], rain["low_streak"] = counter, 0
                # small drop: a stale reading, contributes nothing
            old = num(r, RAINTODAY)
            if old is None or abs(old - rain["total"]) > 0.005:
                c["rain_rows_changed"] += 1
            r[RAINTODAY] = r[MIDNIGHTRAIN] = "%.2f" % rain["total"]
            daily_rain[day] = rain["total"]

        c["rows_out"] = len(kept)
        report.append((name, c, kept))

    blank_frozen_run(frozen, report[-1][1])
    # written only now: a frozen run may reach back into the previous month
    for name, c, kept in report:
        if kept:
            with open(os.path.join(DST, name), "w", newline="") as f:
                for ts, r in kept:
                    f.write(",".join(r) + "\r\n")

    cols = ["rows_in", "rows_out", "dup_timestamps", "dup_rows_dropped",
            "lone_frozen_dropped", "bad_temp_rows_blanked",
            "low_hum_rows_blanked", "frozen_outdoor_rows_blanked",
            "dead_wind_days", "rain_rows_changed",
            "rain_counter_resets", "rain_after_gap_dropped", "big_rain_steps",
            "after_cutoff_dropped", "short_lines_dropped"]
    with open(os.path.join(DST, "report.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["file"] + cols)
        totals = collections.Counter()
        for name, c, kept in report:
            w.writerow([name] + [c[k] for k in cols])
            totals.update(c)
        w.writerow(["TOTAL"] + [totals[k] for k in cols])

    with open(os.path.join(DST, "daily_rain.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "rain_in"])
        for day in sorted(daily_rain):
            w.writerow([day.isoformat(), "%.2f" % daily_rain[day]])


if __name__ == "__main__":
    main()
