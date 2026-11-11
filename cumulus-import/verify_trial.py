#!/usr/bin/env python3
"""Check the trial import: run with TZ=America/Chicago python3 -I verify_trial.py"""

import collections
import datetime
import sqlite3
import time

TRIAL = "/home/jkozik/cumulus-import/trial/weewx.sdb"
BACKUP = "/home/jkozik/cumulus-import/backup/weewx.sdb.pre-cumulus-import-20261108"
DAYFILE = "/home/jkozik/cumulus-import/data/dayfile.txt"

db = sqlite3.connect(f"file:{TRIAL}?mode=ro", uri=True)
bk = sqlite3.connect(f"file:{BACKUP}?mode=ro", uri=True)
print("integrity:", db.execute("pragma integrity_check").fetchone()[0])


def local(ts):
    return time.strftime("%Y-%m-%d %H:%M %Z", time.localtime(ts))


n, lo, hi = db.execute("select count(*), min(dateTime), max(dateTime) from archive").fetchone()
print(f"trial records: {n}  from {local(lo)} to {local(hi)}")
print("records by interval:", db.execute(
    "select interval, count(*) from archive group by interval").fetchall())

# the RF records must be exactly as they were in the backup
rf_start = bk.execute("select min(dateTime) from archive").fetchone()[0]
cols = "dateTime, interval, outTemp, outHumidity, barometer, rain, windSpeed"
before = bk.execute(f"select {cols} from archive order by dateTime").fetchall()
after = db.execute(f"select {cols} from archive where dateTime >= ? order by dateTime",
                   (rf_start,)).fetchall()
print(f"RF records: backup={len(before)} trial={len(after)} identical={before == after}")

# coverage: how many fields are filled in the imported part
fields = ["outTemp", "outHumidity", "dewpoint", "inTemp", "inHumidity", "barometer",
          "rain", "windSpeed", "windGust", "radiation", "UV"]
row = db.execute("select count(*), " + ", ".join(f"count({f})" for f in fields)
                 + " from archive where dateTime < ?", (rf_start,)).fetchone()
print("imported records with a value:",
      ", ".join(f"{f}={c / row[0] * 100:.0f}%" for f, c in zip(fields, row[1:])))

# daily summaries vs Cumulus dayfile (rain total, min/max outdoor temp)
day_cum = collections.defaultdict(list)
for line in open(DAYFILE, encoding="latin-1"):
    f = line.strip().split(",")
    if len(f) > 15:
        d = datetime.datetime.strptime(f[0], "%d/%m/%y").date()
        day_cum[d].append((float(f[14]), float(f[4]), float(f[6])))

summ = {}
for ts, rain in db.execute("select dateTime, sum from archive_day_rain"):
    summ.setdefault(datetime.date.fromtimestamp(ts), {})["rain"] = rain
for ts, mn, mx in db.execute("select dateTime, min, max from archive_day_outTemp"):
    summ.setdefault(datetime.date.fromtimestamp(ts), {}).update(tmin=mn, tmax=mx)

stats = collections.Counter()
worst = []
for d, cands in day_cum.items():
    s = summ.get(d)
    if not s or s.get("rain") is None:
        stats["day missing in trial"] += 1
        continue
    r_err = min(abs(c[0] - s["rain"]) for c in cands)
    stats["rain exact" if r_err < 0.015 else "rain within 0.05" if r_err < 0.06 else "rain off"] += 1
    if s.get("tmax") is not None:
        t_err = min(max(abs(c[1] - s["tmin"]), abs(c[2] - s["tmax"])) for c in cands)
        stats["temp min/max within 1F" if t_err <= 1 else "temp min/max off"] += 1
        if t_err > 1:
            worst.append((t_err, d, (s["tmin"], s["tmax"]), [(c[1], c[2]) for c in cands]))
print(dict(stats))
print("largest temp min/max differences (trial vs Cumulus dayfile):")
for w in sorted(worst, reverse=True)[:8]:
    print("  ", w[1], "trial", w[2], "cumulus", w[3])

print("yearly rain (trial):")
for y, r in db.execute("select strftime('%Y', dateTime, 'unixepoch', 'localtime'), "
                       "round(sum(sum), 2) from archive_day_rain group by 1"):
    print("  ", y, r)
