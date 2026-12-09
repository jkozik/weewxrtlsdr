"""Age of the Naperville webcam image on napervilleweather.net, in whole minutes.
Usage: weewxrtlsdr_webcam_age.py net   (item weewxrtlsdr.webcam.age[net])
Prints the minutes since the image's Last-Modified, or 999 if the site
can't be reached or doesn't say.
The image is fixed2.jpg in the NFS camera folder on 192.168.100.153
(/mnt/nwcom/webcam on .174), served by nginx-divumwx as /webcam/fixed2.jpg.
It updates irregularly (often 10-50 min apart), and DivumWX shows it in
daylight mode only. A short name rather than a URL, so the agent can't be
asked to fetch anything else. Kept under the agent's 3 s Timeout.
Copied from weewxscwvue zabbix/scripts/weewxscw_webcam_age.py.
"""
import email.utils
import sys
import time
import urllib.request

SITES = {
    "net": "https://napervilleweather.net/webcam/fixed2.jpg",
}


def main():
    url = SITES.get(sys.argv[1] if len(sys.argv) > 1 else "")
    if not url:
        return 999
    req = urllib.request.Request("%s?_=%d" % (url, time.time()), method="HEAD",
                                 headers={"User-Agent": "weewxrtlsdr-zabbix-check",
                                          "Cache-Control": "no-cache"})
    try:
        with urllib.request.urlopen(req, timeout=2.5) as r:
            lm = r.headers.get("Last-Modified")
        modified = email.utils.parsedate_to_datetime(lm).timestamp()
    except Exception:
        return 999
    return max(0, int((time.time() - modified) // 60))


print(main())
