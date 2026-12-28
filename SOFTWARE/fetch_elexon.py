"""Download a year of Elexon data to data/raw/elexon_<name>.csv (UTC). No API key needed.
mid = market index price (GBP/MWh), demand = national demand (MW), fuelhh = generation by fuel (MW).

Run from the repo root:  python SOFTWARE/fetch_elexon.py [--only mid demand fuelhh] [--days 365] [--force]
"""
import argparse
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import requests

from safe_save import safe_save

BASE = "https://data.elexon.co.uk/bmrs/api/v1"
CHUNK_DAYS = 7
session = requests.Session()


def get_rows(path, params, tries=4):
    params = {**params, "format": "json"}
    for attempt in range(tries):
        try:
            r = session.get(BASE + path, params=params, timeout=60)
            r.raise_for_status()
            d = r.json()
            return d["data"] if isinstance(d, dict) and "data" in d else d
        except requests.RequestException as e:
            if attempt == tries - 1:
                raise
            wait = 2 ** attempt
            print(f"  retrying in {wait}s ({e})")
            time.sleep(wait)


def chunks(start, end):
    d = start
    while d <= end:
        e = min(d + timedelta(days=CHUNK_DAYS - 1), end)
        yield d, e
        d = e + timedelta(days=1)


DATASETS = {
    # name: (path, params, columns kept, duplicate key)
    "mid": ("/balancing/pricing/market-index",
            lambda s, e: {"from": f"{s}T00:00Z", "to": f"{e + timedelta(days=1)}T00:00Z",
                          "dataProviders": "APXMIDP"},
            ["startTime", "settlementDate", "settlementPeriod", "price", "volume"],
            ["startTime"]),
    "demand": ("/demand/outturn",
               lambda s, e: {"settlementDateFrom": str(s), "settlementDateTo": str(e)},
               ["startTime", "settlementDate", "settlementPeriod",
                "initialDemandOutturn", "initialTransmissionSystemDemandOutturn"],
               ["startTime"]),
    "fuelhh": ("/datasets/FUELHH",
               lambda s, e: {"settlementDateFrom": str(s), "settlementDateTo": str(e)},
               ["startTime", "settlementDate", "settlementPeriod", "fuelType", "generation"],
               ["startTime", "fuelType"]),
}


def fetch(name, start, end, out, force=False):
    path, build, cols, key = DATASETS[name]
    frames = []
    for s, e in chunks(start, end):
        rows = get_rows(path, build(s, e)) or []
        print(f"  {name} {s} to {e}: {len(rows)} rows")
        if not rows:
            sys.exit(f"Not saved: Elexon sent no {name} data for {s} to {e}. The old file has not been changed. Try again later.")
        frames.append(pd.DataFrame(rows))
        time.sleep(0.3)
    df = pd.concat(frames, ignore_index=True)
    df = df[[c for c in cols if c in df.columns]]
    df["startTime"] = pd.to_datetime(df["startTime"], utc=True)
    df = df.drop_duplicates(key, keep="last").sort_values(key)
    p = out / f"elexon_{name}.csv"
    missing = safe_save(df, p, "startTime", force)
    print(f"Saved {len(df)} rows to {p}  ({df['startTime'].min()} to {df['startTime'].max()}, "
          f"{missing} missing half-hours)\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=365)
    ap.add_argument("--only", nargs="+", choices=list(DATASETS), default=list(DATASETS))
    ap.add_argument("--out", default="data/raw")
    ap.add_argument("--force", action="store_true", help="save even if shorter than the saved file or full of gaps")
    a = ap.parse_args()
    end = date.today() - timedelta(days=1)
    start = end - timedelta(days=a.days - 1)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    print(f"Elexon {start} to {end}\n")
    for name in a.only:
        fetch(name, start, end, out, a.force)


if __name__ == "__main__":
    main()
