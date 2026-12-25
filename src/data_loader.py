"""Shared paths, dataset loading, and study definitions."""
from pathlib import Path
import json
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
REPORTS = ROOT / "reports"
START = pd.Timestamp("2026-08-03")
LAUNCH = pd.Timestamp("2026-09-28")
END = pd.Timestamp("2026-11-23")  # exclusive: 16 weeks, 112 days

def load_data(raw_dir=RAW):
    raw_dir = Path(raw_dir)
    files = ["orders", "customers", "stores", "riders",
             "experiment_assignment", "cost_rider_by_hour"]
    data = {name: pd.read_csv(raw_dir / f"{name}.csv") for name in files}
    with (raw_dir / "cost_sheet.json").open(encoding="utf-8") as f:
        data["cost_sheet"] = json.load(f)
    return data

DATASET_URL = "https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797833337810-zippto_night_owl_v1.1.zip"

def download_dataset(raw_dir=RAW):
    """Fetch the competition's supplied ZIP only when needed; no raw data in Git."""
    import io
    import urllib.request
    import zipfile
    raw_dir = Path(raw_dir)
    expected = ["orders.csv","customers.csv","stores.csv","riders.csv",
                "experiment_assignment.csv","cost_rider_by_hour.csv","cost_sheet.json"]
    if all((raw_dir/n).is_file() for n in expected):
        return
    with urllib.request.urlopen(DATASET_URL, timeout=60) as response:
        payload = response.read(80*1024*1024+1)
    if len(payload)>80*1024*1024:
        raise ValueError("Dataset ZIP exceeds download safety limit")
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        selected = {}
        for member in archive.infolist():
            name = Path(member.filename).name
            if name in expected and not member.is_dir():
                if name in selected:
                    raise ValueError(f"Duplicate ZIP member: {name}")
                selected[name] = member
        if set(selected)!=set(expected):
            raise ValueError("Dataset ZIP is missing required files")
        if sum(m.file_size for m in selected.values())>120*1024*1024:
            raise ValueError("Dataset exceeds extraction safety limit")
        raw_dir.mkdir(parents=True,exist_ok=True)
        for name,member in selected.items():
            target=raw_dir/name
            if not target.exists():
                target.write_bytes(archive.read(member))

if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("--download",action="store_true")
    args=parser.parse_args()
    if args.download:
        download_dataset()
    print("Available tables:", list(load_data()))
