"""Download the benchmark source file (500k Chicago Taxi trips), cut slices, and verify SHA-256.

Usage (from project root):
  .venv/bin/python bench/fetch_data.py                # download, slice, verify against MANIFEST.sha256 (or write it if missing)
  .venv/bin/python bench/fetch_data.py --check        # verify existing data/*.csv against data/MANIFEST.sha256
  .venv/bin/python bench/fetch_data.py --skip-download # re-cut slices from existing data/taxi_500k.csv and verify
  .venv/bin/python bench/fetch_data.py --update-manifest # download, slice, and overwrite data/MANIFEST.sha256

Source: City of Chicago, "Taxi Trips (2024-)", Socrata dataset ajtu-isnz.
  * 10 columns (trip_id, taxi_id, start/end timestamps, trip_seconds, trip_miles,
    fare, tips, payment_type, company).
  * Rows ordered by trip_id (a SHA-1-style hash), so the first N rows are a
    pseudo-random sample of the dataset, and every smaller slice (first n rows of
    the 500k file) is a nested subsample with the same date mix.
  * Pinned to trips starting before CUTOFF so pulls stay deterministic.
  * Normalised for both libraries: minimal CSV quoting and ".000" stripped from
    timestamps so both libraries parse with FMT = "%Y-%m-%dT%H:%M:%S".
"""
import csv
import hashlib
import io
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
MANIFEST = DATA / "MANIFEST.sha256"
URL = "https://data.cityofchicago.org/resource/ajtu-isnz.csv"
COLUMNS = [
    "trip_id",
    "taxi_id",
    "trip_start_timestamp",
    "trip_end_timestamp",
    "trip_seconds",
    "trip_miles",
    "fare",
    "tips",
    "payment_type",
    "company",
]
CUTOFF = "2026-12-01T00:00:00"
TOTAL, PAGE = 500_000, 50_000
SLICES = [
    1_000,
    10_000,
    15_000,
    20_000,
    25_000,
    30_000,
    35_000,
    40_000,
    50_000,
    75_000,
    100_000,
    150_000,
    200_000,
    500_000,
]


def name(n):
    return f"taxi_{n // 1000}k.csv"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_manifest(quiet: bool = False) -> bool:
    if not MANIFEST.exists():
        if not quiet:
            print("data/MANIFEST.sha256 not found.", file=sys.stderr)
        return False
    entries = []
    for line in MANIFEST.read_text().splitlines():
        line = line.strip()
        if line:
            digest, fname = line.split(None, 1)
            entries.append((digest, fname.strip()))
    if not entries:
        return False
    ok = True
    for expected, fname in entries:
        p = DATA / fname
        if not p.exists():
            if not quiet:
                print(f"MISSING: data/{fname}", file=sys.stderr)
            ok = False
            continue
        actual = sha256_file(p)
        if actual != expected:
            if not quiet:
                print(
                    f"MISMATCH: data/{fname}\n  expected {expected}\n  got      {actual}",
                    file=sys.stderr,
                )
            ok = False
    if ok and not quiet:
        print(f"Verified {len(entries)} files against data/MANIFEST.sha256 (all SHA-256 OK).")
    return ok


def write_manifest():
    with open(MANIFEST, "w") as m:
        for n in SLICES:
            p = DATA / name(n)
            m.write(f"{sha256_file(p)}  {p.name}\n")
    print(f"Wrote data/MANIFEST.sha256 for {len(SLICES)} files.")


def fetch_page(offset):
    q = {
        "$select": ",".join(COLUMNS),
        "$where": f"trip_start_timestamp < '{CUTOFF}'",
        "$order": "trip_id",
        "$limit": str(PAGE),
        "$offset": str(offset),
    }
    url = URL + "?" + urllib.parse.urlencode(q)
    for attempt in range(5):
        try:
            with urllib.request.urlopen(url, timeout=600) as r:
                return r.read().decode("utf-8")
        except Exception as e:
            print(f"  offset {offset}: {e}; retry {attempt + 1}", file=sys.stderr)
            time.sleep(2**attempt)
    raise SystemExit(f"failed to fetch offset {offset}")


def norm(cell):
    return cell[:-4] if len(cell) == 23 and cell.endswith(".000") and cell[10] == "T" else cell


def download():
    DATA.mkdir(exist_ok=True)
    out = DATA / name(TOTAL)
    rows = 0
    with open(out, "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(COLUMNS)
        for offset in range(0, TOTAL, PAGE):
            rd = csv.reader(io.StringIO(fetch_page(offset), newline=""))
            if next(rd) != COLUMNS:
                raise SystemExit("unexpected header from Socrata")
            for row in rd:
                w.writerow([norm(c) for c in row])
                rows += 1
            print(f"  fetched {rows:,} rows")
    if rows != TOTAL:
        raise SystemExit(f"expected {TOTAL} rows, got {rows}")


def cut_slices():
    src = (DATA / name(TOTAL)).read_text().splitlines(keepends=True)
    for n in SLICES:
        if n != TOTAL:
            (DATA / name(n)).write_text("".join(src[: n + 1]))
    print(f"Cut {len(SLICES)} slices in data/.")


def main():
    args = set(sys.argv[1:])
    unknown = args - {"--check", "--skip-download", "--update-manifest"}
    if unknown:
        raise SystemExit(f"Unknown arguments: {sorted(unknown)}")

    if "--check" in args:
        sys.exit(0 if verify_manifest() else 1)

    if "--skip-download" not in args:
        download()
    cut_slices()

    if "--update-manifest" in args or not MANIFEST.exists():
        write_manifest()
    elif not verify_manifest():
        raise SystemExit(
            "SHA-256 verification against data/MANIFEST.sha256 failed! "
            "Pass --update-manifest if an intentional dataset refresh was requested."
        )


if __name__ == "__main__":
    main()
