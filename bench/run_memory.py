"""Memory runs: drives mem_avg_miles_per_day.py, one fresh process per measurement.

Run from the project root:  .venv/bin/python bench/run_memory.py
Writes bench/results_memory.csv.

Peak RSS (median of RUNS) is the headline metric. tracemalloc columns
(*_read_tm_mb, *_compute_tm_mb) are Python-allocator-only and NOT comparable
across libraries (pandas keeps its numeric and Arrow string data outside
Python's allocator). MB = 10^6 bytes.
"""
import csv
import json
import statistics
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = sys.executable
SCRIPT = str(ROOT / "bench" / "mem_avg_miles_per_day.py")
RUNS = 3
SIZES = [1_000, 10_000, 15_000, 20_000, 25_000, 30_000, 35_000, 40_000,
         50_000, 75_000, 100_000, 150_000, 200_000, 500_000]
MB = 1e6


def run(*args):
    out = subprocess.run([PY, SCRIPT, *args], check=True, capture_output=True, text=True)
    return json.loads(out.stdout)


def median_rss(*args):
    return statistics.median(run("rss", *args)["peak_rss"] for _ in range(RUNS)) / MB


def main():
    rows = []
    for n in SIZES:
        name = f"taxi_{n // 1000}k"
        path = str(ROOT / "data" / f"{name}.csv")
        row = {"file": name, "rows": n, "file_mb": round(Path(path).stat().st_size / MB, 1)}
        for lib in ("pandas", "pizzlies"):
            row[f"{lib}_rss_mb"] = round(median_rss(lib, path), 1)
            tr = run("trace", lib, path)
            row[f"{lib}_read_tm_mb"] = round(tr["read_peak"] / MB, 1)
            row[f"{lib}_compute_tm_mb"] = round(tr["compute_extra_peak"] / MB, 1)
            if lib == "pandas" and n == SIZES[0]:
                print(f"pandas string dtype: {tr['str_dtype']} (storage={tr['str_storage']})")
        row["rss_ratio"] = round(row["pizzlies_rss_mb"] / row["pandas_rss_mb"], 2)
        print(row)
        rows.append(row)

    blank = {k: "" for k in rows[0]}
    py = round(median_rss("none"), 1)
    rows.append({**blank, "file": "baseline: python only", "pandas_rss_mb": py, "pizzlies_rss_mb": py})
    rows.append({**blank, "file": "baseline: import only",
                 "pandas_rss_mb": round(median_rss("pandas", "-", "import-only"), 1),
                 "pizzlies_rss_mb": round(median_rss("pizzlies", "-", "import-only"), 1)})

    with open(ROOT / "bench" / "results_memory.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print("Saved bench/results_memory.csv")


if __name__ == "__main__":
    main()
