"""Where pizzlies' CSV read spends its time, on the real taxi data.

Run from the project root:  .venv/bin/python bench/profile_read.py [file]
Writes bench/results_read_profile.csv (default file: taxi_500k).

Replays the steps of pizzlies 0.3.0's read_csv (csv.reader -> rows held in a
list -> zip(*rows) transposition -> _parse_csv_column per column) with a timer
on each, then times the date parse used by the benchmark. Median of RUNS, with
gc.collect() between runs. Also records, per column, how many cells type
inference regex-checks: string columns fail each pattern on their first value
and short-circuit, so only the numeric columns are scanned in full.
"""
import csv
import gc
import statistics
import sys
import time
from pathlib import Path

import pizzlies as pz
from pizzlies._plugin.utils import _CSV_INT, _parse_csv_column

from tasks import FMT

ROOT = Path(__file__).resolve().parent.parent
RUNS = 3


def _first_non_null(values):
    return next((x for x in values if x is not None), "")


def steps(path):
    t = {}
    t0 = time.perf_counter()
    with open(path, newline="", encoding="utf-8") as f:
        rd = csv.reader(f)
        header = next(rd)
        rows = list(rd)
    t1 = time.perf_counter()
    cols = list(zip(*rows, strict=True))
    t2 = time.perf_counter()
    del rows
    parsed, per_col = {}, {}
    for name, cells in zip(header, cols):
        c0 = time.perf_counter()
        parsed[name] = _parse_csv_column(cells)
        per_col[name] = time.perf_counter() - c0
    t3 = time.perf_counter()
    t.update(csv_reader=t1 - t0, transpose=t2 - t1, parse=t3 - t2)
    t["parse_numeric"] = sum(
        v for k, v in per_col.items() if not isinstance(_first_non_null(parsed[k]), str)
    )
    t["parse_string"] = t["parse"] - t["parse_numeric"]
    return t, header, cols, parsed


def regex_scan(header, cols):
    """Cells each column's type inference regex-checks, replaying _parse_csv_column:
    the int pattern runs until a cell fails, then the int-or-float pattern, then
    the bool pattern, each stopping at its first failure."""
    from pizzlies._plugin.utils import _CSV_BOOL, _CSV_FLOAT

    checks = [
        lambda v: _CSV_INT.fullmatch(v),
        lambda v: _CSV_INT.fullmatch(v) or _CSV_FLOAT.fullmatch(v),
        lambda v: _CSV_BOOL.fullmatch(v),
    ]
    out = {}
    for name, cells in zip(header, cols):
        present = [v for v in cells if v]
        scanned = 0
        for ok in checks:
            for v in present:
                scanned += 1
                if not ok(v):
                    break
            else:
                break  # every cell matched: the type is settled
        out[name] = scanned
    return out


def main():
    name = sys.argv[1] if len(sys.argv) > 1 else "taxi_500k"
    path = ROOT / "data" / f"{name}.csv"
    runs = {
        k: []
        for k in (
            "csv_reader",
            "transpose",
            "parse",
            "parse_numeric",
            "parse_string",
            "read_csv_total",
            "to_date",
            "compute_total",
        )
    }
    for _ in range(RUNS):
        gc.collect()
        t, header, cols, parsed = steps(path)
        for k, v in t.items():
            runs[k].append(v)
        scans = regex_scan(header, cols)
        del cols, parsed
        gc.collect()
        t0 = time.perf_counter()
        df = pz.read_csv(str(path))
        runs["read_csv_total"].append(time.perf_counter() - t0)
        t0 = time.perf_counter()
        df.with_columns(day=pz.col("trip_start_timestamp").str.to_date(FMT))
        runs["to_date"].append(time.perf_counter() - t0)
        t0 = time.perf_counter()
        (
            df.with_columns(day=pz.col("trip_start_timestamp").str.to_date(FMT))
            .group_by("day")
            .agg(pz.col("trip_miles").mean())
            .sort("day")
        )
        runs["compute_total"].append(time.perf_counter() - t0)
        del df

    labels = {
        "csv_reader": "csv.reader builds a str per cell and holds every row",
        "transpose": "zip(*rows) turns rows into columns",
        "parse": "type inference and int/float conversion, all columns",
        "parse_numeric": "  of which numeric columns (regex on every cell + int/float)",
        "parse_string": "  of which string columns (regex stops at the first cell)",
        "read_csv_total": "pz.read_csv end to end",
        "to_date": "str.to_date on trip_start_timestamp",
        "compute_total": "full compute (to_date + group_by + mean + sort)",
    }
    rows = [
        {"id": k, "label": labels[k], "value": round(statistics.median(v), 3), "unit": "s"}
        for k, v in runs.items()
    ]
    rows.append(
        {
            "id": "file_mb",
            "label": f"{name}.csv size on disk",
            "value": round(path.stat().st_size / 1e6, 1),
            "unit": "MB",
        }
    )
    numeric = [k for k, n in scans.items() if n > 3]
    rows.append(
        {
            "id": "cols_full_scan",
            "label": "columns regex-scanned on every cell: " + " ".join(numeric),
            "value": len(numeric),
            "unit": "columns",
        }
    )
    rows.append(
        {
            "id": "cols_short_circuit",
            "label": "columns whose regex checks stopped at the first value (3 cells checked): "
            + " ".join(k for k in scans if k not in numeric),
            "value": len(scans) - len(numeric),
            "unit": "columns",
        }
    )

    out = ROOT / "bench" / "results_read_profile.csv"
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["id", "label", "value", "unit"])
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(f"{r['value']:>10} {r['unit']:<8} {r['label']}")
    print(f"Saved {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
