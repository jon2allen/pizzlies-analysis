"""In-process timings: average trip_miles per day, pandas vs pizzlies.

Run from the project root:  .venv/bin/python bench/avg_miles_per_day.py
Writes bench/results_avg_miles_per_day.csv.

Both libraries are imported once; each run reads and computes in the same
process. Between runs the previous frame and result are dropped and gc.collect()
runs, so freeing the last run's ~5M Python objects (pizzlies) never lands inside
the next run's read timer. The cyclic GC stays enabled during timed work, as it
would be for a user.
"""
import csv
import gc
import statistics
import time
from pathlib import Path

import pandas as pd
import pizzlies as pz

from tasks import FMT, LIBS, result_days_values

ROOT = Path(__file__).resolve().parent.parent
FILES = ["taxi_1k", "taxi_10k", "taxi_100k", "taxi_500k"]
RUNS, WARMUP, TOL = 5, 1, 1e-9


def bench(lib, path):
    read, compute = LIBS[lib]
    reads, comps, totals = [], [], []
    for i in range(WARMUP + RUNS):
        df = result = None  # release the previous run's objects...
        gc.collect()        # ...and reclaim them outside the timers
        t0 = time.perf_counter()
        df = read(path)
        t1 = time.perf_counter()
        result = compute(df)
        t2 = time.perf_counter()
        if i >= WARMUP:
            reads.append(t1 - t0)
            comps.append(t2 - t1)
            totals.append(t2 - t0)
    ms = lambda xs: statistics.median(xs) * 1000
    nrows, nulls = len(df), (int(df["trip_miles"].isna().sum()) if lib == "pandas"
                             else df["trip_miles"].null_count())
    days, vals = result_days_values(lib, result)
    del df, result
    gc.collect()
    return ms(reads), ms(comps), ms(totals), nrows, nulls, days, vals


def check_to_date(path):
    df = pz.read_csv(str(path))
    a = df.with_columns(d=pz.col("trip_start_timestamp").str.to_date(FMT))["d"].to_list()
    b = df.with_columns(d=pz.col("trip_start_timestamp").str.to_datetime(FMT).dt.date())["d"].to_list()
    assert a == b, "str.to_date and str.to_datetime().dt.date() disagree"


def main():
    print(f"pandas {pd.__version__}, pizzlies {pz.__version__ if hasattr(pz, '__version__') else '?'}")
    check_to_date(ROOT / "data" / "taxi_10k.csv")
    rows_out = []
    for name in FILES:
        path = ROOT / "data" / f"{name}.csv"
        pd_r, pd_c, pd_t, n, pd_nulls, pd_days, pd_vals = bench("pandas", path)
        pz_r, pz_c, pz_t, _, pz_nulls, pz_days, pz_vals = bench("pizzlies", path)

        same_days = pd_days == pz_days
        diffs = [abs(a - b) for a, b in zip(pd_vals, pz_vals)
                 if not (a != a and b is None)]  # skip NaN/None pairs (all-null day)
        max_diff = max(diffs) if diffs else 0.0
        match = same_days and len(pd_vals) == len(pz_vals) and max_diff <= TOL
        print(f"== {name}: rows={n} nulls pandas={pd_nulls} pizzlies={pz_nulls} "
              f"days={len(pd_days)}/{len(pz_days)} match={match}")

        rows_out.append({
            "file": name, "rows": n, "days": len(pd_days),
            "pandas_read_ms": round(pd_r, 2), "pandas_compute_ms": round(pd_c, 2),
            "pandas_total_ms": round(pd_t, 2),
            "pizzlies_read_ms": round(pz_r, 2), "pizzlies_compute_ms": round(pz_c, 2),
            "pizzlies_total_ms": round(pz_t, 2),
            "ratio_total": round(pz_t / pd_t, 1),
            "max_abs_diff": f"{max_diff:.3g}", "match": "yes" if match else "no",
        })

    out = ROOT / "bench" / "results_avg_miles_per_day.csv"
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows_out[0]))
        w.writeheader()
        w.writerows(rows_out)
    print(pd.DataFrame(rows_out).to_string(index=False))
    print(f"Saved {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
