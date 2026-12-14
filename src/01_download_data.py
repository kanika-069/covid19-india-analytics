"""01_download_data.py - download the public COVID-19 source files and record where they came from.

Sources (all public, read-only archives on GitHub):
  * covid19india.org API archive  - state-wise daily cumulative cases, recoveries, deaths and tests
  * covid19india.org API archive  - CoWIN state-wise cumulative vaccination
  * covid19india.org API archive  - state population (meta.population, MoHFW projections for 2021)
  * Our World in Data             - country daily cases and deaths (WHO data), for the India vs world comparison
Writes data/raw/* and data/raw/SOURCES.csv (url, bytes, sha256, download time).
"""
import csv, hashlib, json, sys, urllib.request, datetime as dt
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
B = "https://raw.githubusercontent.com/covid19india/api/gh-pages"
FILES = {
    "states.csv": f"{B}/csv/latest/states.csv",
    "state_wise.csv": f"{B}/csv/latest/state_wise.csv",
    "cowin_vaccine_data_statewise.csv": f"{B}/csv/latest/cowin_vaccine_data_statewise.csv",
    "data.min.json": f"{B}/v4/min/data.min.json",
    "owid_full_data.csv": "https://raw.githubusercontent.com/owid/covid-19-data/master/public/data/cases_deaths/full_data.csv",
}
OWID_KEEP = ["India", "United States", "Brazil", "United Kingdom", "Russia", "World"]


def main(offline: bool = False) -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    rows = []
    for name, url in FILES.items():
        path = RAW / name
        if not (offline and path.exists()):
            with urllib.request.urlopen(url, timeout=120) as r:
                path.write_bytes(r.read())
        data = path.read_bytes()
        rows.append([name, url, len(data), hashlib.sha256(data).hexdigest(),
                     dt.datetime.now().isoformat(timespec="seconds")])
        print(f"  {name:36s} {len(data):>11,d} bytes")
    # population table from the JSON meta block
    meta = json.loads((RAW / "data.min.json").read_text())
    with open(RAW / "state_population.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["state_code", "population"])
        for code, v in sorted(meta.items()):
            w.writerow([code, v.get("meta", {}).get("population", "")])
    # the OWID file is ~20 MB; keep only the comparison countries (the full file is git-ignored)
    with open(RAW / "owid_full_data.csv") as src, open(RAW / "owid_selected.csv", "w", newline="") as dst:
        r = csv.reader(src); w = csv.writer(dst); w.writerow(next(r))
        for row in r:
            if row[1] in OWID_KEEP:
                w.writerow(row)
    with open(RAW / "SOURCES.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["file", "url", "bytes", "sha256", "downloaded_at"]); w.writerows(rows)
    print("Wrote data/raw/SOURCES.csv, state_population.csv and owid_selected.csv")


if __name__ == "__main__":
    main(offline="--offline" in sys.argv)
