#!/usr/bin/env python3
"""Polite scraper for the public summary data of https://epsteinnetwork.org.

The site is a static single-page application. It reads JSON files below /data/.
This script downloads only the summary files (about 15 requests, 5 MB).
It does not download the 1.4 million document pages.

robots.txt on the site (read 2026-12-20): "User-agent: *  Allow: /".

Usage:  python3 scrape.py            # skips files that are already on disk
        python3 scrape.py --refresh  # downloads all files again
"""
import json
import pathlib
import re
import sys
import time
import urllib.request

BASE = "https://epsteinnetwork.org"
RAW = pathlib.Path(__file__).parent / "data" / "raw"
DELAY_SECONDS = 1.0
USER_AGENT = "research-scraper/1.0 (summary files only)"

# The node of the central name in the network. The link file of this node
# gives the email counterpart counts.
CENTRAL_NAME_ID = "cdc050c326dd7a32"

DATA_FILES = [
    "stats.json",                 # corpus totals, releases, document types, years
    "timeline/years.json",        # documents per year
    "emails/index.json",          # deduplicated emails per month
    "flights/legs.json",          # flight legs read from the records
    "overview/1000.json",         # 1,000 most frequent names
    "overview/10000.json",        # 10,000 most frequent names (labels for the network)
    "links/edges.json",           # email-header network (ids and weighted edges)
    "links/offshore.json",        # name matches with the ICIJ offshore database
    f"links/{CENTRAL_NAME_ID[:2]}/{CENTRAL_NAME_ID}.json",
]


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return resp.read()


def airport_coordinates() -> dict:
    """The site keeps airport coordinates in a script chunk, not in /data/."""
    home = fetch(BASE + "/").decode("utf-8")
    entry = re.search(r'src="(/assets/index-[^"]+\.js)"', home).group(1)
    entry_js = fetch(BASE + entry).decode("utf-8")
    chunk = re.search(r"assets/(FlightsMap-[A-Za-z0-9_-]+\.js)", entry_js).group(1)
    time.sleep(DELAY_SECONDS)
    js = fetch(f"{BASE}/assets/{chunk}").decode("utf-8")
    pairs = re.findall(r'[{,]"?([A-Z0-9]{3})"?:\[(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)\]', js)
    return {code: [float(lon), float(lat)] for code, lon, lat in pairs}


def main() -> None:
    refresh = "--refresh" in sys.argv
    RAW.mkdir(parents=True, exist_ok=True)
    for rel in DATA_FILES:
        out = RAW / rel
        if out.exists() and not refresh:
            print(f"cached   {rel}")
            continue
        out.parent.mkdir(parents=True, exist_ok=True)
        body = fetch(f"{BASE}/data/{rel}")
        json.loads(body)  # fail loudly if the site returns something else
        out.write_bytes(body)
        print(f"fetched  {rel}  ({len(body):,} bytes)")
        time.sleep(DELAY_SECONDS)

    coords_file = RAW / "flights" / "airport_coordinates.json"
    if refresh or not coords_file.exists():
        coords = airport_coordinates()
        coords_file.write_text(json.dumps(coords, indent=0, sort_keys=True))
        print(f"fetched  airport coordinates ({len(coords)} airports)")
    else:
        print("cached   flights/airport_coordinates.json")


if __name__ == "__main__":
    main()
