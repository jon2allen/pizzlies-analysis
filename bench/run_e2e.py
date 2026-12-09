"""Fresh-process timings: drives e2e_avg_miles_per_day.py and bare imports.

Run from the project root:  .venv/bin/python bench/run_e2e.py
Writes bench/results_e2e.csv and bench/results_e2e_breakeven.csv.

Each run is a new `python` process (startup + import + read + compute + exit),
timed with perf_counter around subprocess.run. pandas and pizzlies alternate
run by run so slow drift on the machine hits both alike. One untimed warm-up
per command fills the OS file cache.
"""
import csv
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = sys.executable
SCRIPT = str(ROOT / "bench" / "e2e_avg_miles_per_day.py")
RUNS = 10
MAIN = [1_000, 10_000, 100_000, 500_000]
BREAKEVEN = [10_000, 15_000, 20_000, 25_000, 30_000, 35_000, 40_000, 50_000]
IMPORTS = [("python -c pass", "pass"),
           ("python -c 'import pandas'", "import pandas"),
           ("python -c 'import pizzlies'", "import pizzlies")]


def wall(cmd):
    t0 = time.perf_counter()
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)
    return (time.perf_counter() - t0) * 1000


def interleaved(cmds):
    for c in cmds:
        wall(c)  # warm-up
    times = [[] for _ in cmds]
    for _ in range(RUNS):
        for i, c in enumerate(cmds):
            times[i].append(wall(c))
    return times


def stats(xs):
    return (round(statistics.median(xs), 1), round(min(xs), 1),
            round(max(xs), 1), round(statistics.stdev(xs), 1))


def lib_cmds(n):
    path = str(ROOT / "data" / f"taxi_{n // 1000}k.csv")
    return [[PY, SCRIPT, "pandas", path], [PY, SCRIPT, "pizzlies", path]]


def main():
    e2e_rows, be_rows = [], []
    for n in sorted(set(MAIN) | set(BREAKEVEN)):
        pd_t, pz_t = interleaved(lib_cmds(n))
        p, z = stats(pd_t), stats(pz_t)
        ratio = round(z[0] / p[0], 2)
        faster = "pizzlies" if z[0] < p[0] else "pandas"
        print(f"{n:>7,} rows  pandas {p[0]:8.1f} ms (sd {p[3]})  pizzlies {z[0]:8.1f} ms (sd {z[3]})")
        if n in MAIN:
            e2e_rows.append({"kind": "e2e", "name": f"taxi_{n // 1000}k", "rows": n,
                             "pandas_ms": p[0], "pizzlies_ms": z[0],
                             "ratio_pizzlies_over_pandas": ratio, "winner": faster, "wall_ms": ""})
        if n in BREAKEVEN:
            be_rows.append({"rows": n,
                            "pandas_ms": p[0], "pandas_min_ms": p[1], "pandas_max_ms": p[2], "pandas_sd_ms": p[3],
                            "pizzlies_ms": z[0], "pizzlies_min_ms": z[1], "pizzlies_max_ms": z[2], "pizzlies_sd_ms": z[3],
                            "ratio_pizzlies_over_pandas": ratio, "faster": faster})

    imp = interleaved([[PY, "-c", code] for _, code in IMPORTS])
    for (label, _), ts in zip(IMPORTS, imp):
        print(f"{label}: {stats(ts)[0]} ms")
        e2e_rows.append({"kind": "import", "name": label, "rows": "", "pandas_ms": "",
                         "pizzlies_ms": "", "ratio_pizzlies_over_pandas": "", "winner": "",
                         "wall_ms": stats(ts)[0]})

    for fname, rows in [("results_e2e.csv", e2e_rows), ("results_e2e_breakeven.csv", be_rows)]:
        with open(ROOT / "bench" / fname, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        print(f"Saved bench/{fname}")


if __name__ == "__main__":
    main()
