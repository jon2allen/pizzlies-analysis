# pizzlies vs pandas: Reproducible CSV & Group-By Benchmark

Reproducible benchmark comparing **`pizzlies 0.3.0`** (a pure-Python, Narwhals-backed eager DataFrame library built on `dict[str, list]`) against **`pandas 3.1.2`** (with `pyarrow` string storage) on real Chicago Taxi Trips CSVs from **1,000 to 500,000 rows**.

**Benchmark task:** Read a 10-column Chicago Taxi Trips CSV, parse `trip_start_timestamp` to calendar date, compute mean `trip_miles` per day, and sort by day (`bench/tasks.py`). Both libraries produce identical day sets and daily means (within floating-point noise $\le 3 \times 10^{-14}$).

---

## Reproduce in One Command

Clone the repository and run `./run.sh` (requires Python 3.11+):

```bash
./run.sh
```

`./run.sh` automatically:
1. Creates `.venv` and installs pinned dependencies from [`requirements.txt`](requirements.txt).
2. Unpacks the bundled [`data/taxi_500k.csv.xz`](data/taxi_500k.csv.xz) archive (18.9 MB, no network needed), cuts all 14 nested slices (`1k`-`500k`), and verifies every slice against [`data/MANIFEST.sha256`](data/MANIFEST.sha256) via [`bench/fetch_data.py`](bench/fetch_data.py) (~1.2 seconds total).
3. Runs all 4 benchmark suites (`avg_miles_per_day.py`, `run_e2e.py`, `run_memory.py`, `profile_read.py`).
4. Regenerates [`bench/summary.json`](bench/summary.json), [`bench/charts/*.svg`](bench/charts/), [`bench/report.md`](bench/report.md), and the results section below.

After running, compare your machine's timings against the committed baseline with:

```bash
git diff bench/
```

### Additional `./run.sh` Options

| Command | Description |
| :--- | :--- |
| `./run.sh` | Full end-to-end setup, offline dataset unpack + SHA-256 verification, benchmark execution, and report update |
| `./run.sh --skip-data` | Skip SHA-256 check/unpack and use existing `data/taxi_*.csv` |
| `./run.sh --refresh-data` | Re-download 500k rows from Chicago Socrata and rebuild `data/taxi_500k.csv.xz` + `data/MANIFEST.sha256` |
| `./run.sh --report-only` | Rebuild `summary.json`, SVG charts, `bench/report.md`, and `README.md` from `bench/results_*.csv` |

---

## Results

<!-- BEGIN GENERATED RESULTS -->

**Baseline environment:** `Apple M4` (Darwin 27.0.0 (arm64), 16.0 GB RAM) · Python `3.11.14` · `pandas 3.1.2` (`pyarrow 26.0.1`) · `pizzlies 0.3.0` (`narwhals 2.31.0`)

| Metric | Value | Notes |
|:---|---:|:---|
| In-process speed (`1k` → `500k`) | **3.5× → 40.2×** slower | `pandas` faster at every size once imported |
| Fresh-process speed break-even | **~40,000 rows** | Exact linear crossing: `42,171` (OLS fit: `42,071`) |
| Fresh-process linear fit (`10k`-`50k`) | `pandas`: `252.9 + 0.10 ms/1k` | `pizzlies`: `43.4 + 5.08 ms/1k` |
| Fresh-process peak RSS break-even | **~145,000 rows** | Log-axis crossing: `143,416` (linear: `144,465`) |
| Peak RSS growth per row | `pandas`: `0.69 KB/row` | `pizzlies`: `1.27 KB/row` (decimal KB = $10^3$ B) |
| `pizzlies` 500k read breakdown | `2.107 s` (`5.17×` file size RSS) | `csv.reader` share: `44.7%` |
| Numerical result agreement | **`all_match = True`** | Same calendar days and daily means within `1e-9` on all files |

![In-process timings](bench/charts/inproc.svg)

![Fresh-process speed break-even](bench/charts/e2e_breakeven.svg)

![Fresh-process peak RSS memory break-even](bench/charts/memory_breakeven.svg)

### In process (ms, median of 5)

| file      |   rows |   days |   pandas_read_ms |   pandas_compute_ms |   pandas_total_ms |   pizzlies_read_ms |   pizzlies_compute_ms |   pizzlies_total_ms |   ratio_total |   max_abs_diff | match   |
|:----------|-------:|-------:|-----------------:|--------------------:|------------------:|-------------------:|----------------------:|--------------------:|--------------:|---------------:|:--------|
| taxi_1k   |   1000 |    640 |             0.64 |                0.71 |              1.41 |               2.22 |                  2.62 |                4.99 |           3.5 |       3.55e-15 | yes     |
| taxi_10k  |  10000 |   1033 |             2.11 |                1.69 |              3.8  |              21.25 |                 22.47 |               43.62 |          11.5 |       2.84e-14 | yes     |
| taxi_100k | 100000 |   1035 |             5.97 |               10.7  |             16.56 |             302.49 |                217.33 |              520.07 |          31.4 |       7.11e-15 | yes     |
| taxi_500k | 500000 |   1036 |            26.47 |               52.54 |             79.09 |            2010.47 |               1157.7  |             3181.99 |          40.2 |       1.42e-14 | yes     |

### End to end and import (ms, median of 10)

| kind   | name                        |   rows |   pandas_ms |   pizzlies_ms |   ratio_pizzlies_over_pandas | winner   |   wall_ms |
|:-------|:----------------------------|-------:|------------:|--------------:|-----------------------------:|:---------|----------:|
| e2e    | taxi_1k                     |   1000 |       266.1 |          52.6 |                         0.2  | pizzlies |           |
| e2e    | taxi_10k                    |  10000 |       252.7 |          94.2 |                         0.37 | pizzlies |           |
| e2e    | taxi_100k                   | 100000 |       266.1 |         590.3 |                         2.22 | pandas   |           |
| e2e    | taxi_500k                   | 500000 |       331   |        3330.7 |                        10.06 | pandas   |           |
| import | python -c pass              |        |             |               |                              |          |      14   |
| import | python -c 'import pandas'   |        |             |               |                              |          |     232.4 |
| import | python -c 'import pizzlies' |        |             |               |                              |          |      28   |

### End-to-end break-even runs (ms, 10 runs each)

|   rows |   pandas_ms |   pandas_min_ms |   pandas_max_ms |   pandas_sd_ms |   pizzlies_ms |   pizzlies_min_ms |   pizzlies_max_ms |   pizzlies_sd_ms |   ratio_pizzlies_over_pandas | faster   |
|-------:|------------:|----------------:|----------------:|---------------:|--------------:|------------------:|------------------:|-----------------:|-----------------------------:|:---------|
|  10000 |       252.7 |           248.4 |           392.4 |           44.5 |          94.2 |              93.6 |              99.2 |              1.7 |                         0.37 | pizzlies |
|  15000 |       254.6 |           253   |           291.6 |           11.6 |         120   |             117.8 |             147.8 |              9   |                         0.47 | pizzlies |
|  20000 |       254.2 |           251.8 |           277.1 |            7.4 |         144.2 |             142.3 |             148.3 |              1.6 |                         0.57 | pizzlies |
|  25000 |       260.9 |           256.3 |           313   |           21.8 |         172.4 |             166.7 |             190.5 |              7.4 |                         0.66 | pizzlies |
|  30000 |       257.2 |           249   |           331.2 |           24.8 |         196.6 |             193   |             203.3 |              3.7 |                         0.76 | pizzlies |
|  35000 |       251   |           245.5 |           253.9 |            2.6 |         219.3 |             216.6 |             224.4 |              2.8 |                         0.87 | pizzlies |
|  40000 |       255.3 |           249.3 |           273.3 |            7.3 |         244.4 |             241.1 |             248.5 |              2.5 |                         0.96 | pizzlies |
|  50000 |       260.1 |           249.5 |           375.6 |           39.7 |         299.4 |             292.7 |             387.4 |             28.2 |                         1.15 | pandas   |

### Memory (MB = 10^6 B; RSS = median of 3 fresh processes; *_tm_* = Python-allocator tracemalloc above import, not cross-library comparable)

| file                  |   rows |   file_mb |   pandas_rss_mb |   pandas_read_tm_mb |   pandas_compute_tm_mb |   pizzlies_rss_mb |   pizzlies_read_tm_mb |   pizzlies_compute_tm_mb |   rss_ratio |
|:----------------------|-------:|----------:|----------------:|--------------------:|-----------------------:|------------------:|----------------------:|-------------------------:|------------:|
| taxi_1k               |   1000 |       0.3 |            99.5 |                 0.4 |                    0.1 |              26   |                   4.8 |                      1.2 |        0.26 |
| taxi_10k              |  10000 |       2.5 |           106.9 |                 0.7 |                    0.9 |              36.9 |                  15.1 |                      2   |        0.35 |
| taxi_15k              |  15000 |       3.8 |           111.2 |                 0.9 |                    1.3 |              43.4 |                  20.8 |                      2.4 |        0.39 |
| taxi_20k              |  20000 |       5.1 |           114.5 |                 1   |                    1.7 |              49.3 |                  26.6 |                      2.9 |        0.43 |
| taxi_25k              |  25000 |       6.3 |           119.7 |                 1.9 |                    2.1 |              55.9 |                  32.4 |                      3.3 |        0.47 |
| taxi_30k              |  30000 |       7.6 |           123.4 |                 2.2 |                    2.5 |              62.8 |                  37.9 |                      3.7 |        0.51 |
| taxi_35k              |  35000 |       8.9 |           126.9 |                 2.6 |                    3   |              69.6 |                  43.9 |                      4.2 |        0.55 |
| taxi_40k              |  40000 |      10.2 |           130   |                 2.8 |                    3.4 |              75.1 |                  49.6 |                      4.6 |        0.58 |
| taxi_50k              |  50000 |      12.7 |           137.6 |                 3.4 |                    4.2 |              88.6 |                  61.1 |                      5.5 |        0.64 |
| taxi_75k              |  75000 |      19   |           156.4 |                 4.9 |                    6.3 |             120.5 |                  89.4 |                      7.6 |        0.77 |
| taxi_100k             | 100000 |      25.4 |           176.4 |                 6.3 |                    8.4 |             152.3 |                 117.5 |                      9.7 |        0.86 |
| taxi_150k             | 150000 |      38.1 |           214.1 |                 9.1 |                   12.6 |             217.1 |                 175.4 |                     14   |        1.01 |
| taxi_200k             | 200000 |      50.8 |           253.1 |                11.6 |                   16.8 |             288.1 |                 231.6 |                     18.2 |        1.14 |
| taxi_500k             | 500000 |     127   |           440.5 |                28   |                   42   |             657.1 |                 574.9 |                     43.8 |        1.49 |
| baseline: python only |        |           |            13.4 |                     |                        |              13.4 |                       |                          |             |
| baseline: import only |        |           |            95.5 |                     |                        |              18.9 |                       |                          |             |

### pizzlies read profile, taxi_500k

| id                 | label                                                                                                                                                 |   value | unit    |
|:-------------------|:------------------------------------------------------------------------------------------------------------------------------------------------------|--------:|:--------|
| csv_reader         | csv.reader builds a str per cell and holds every row                                                                                                  |   0.942 | s       |
| transpose          | zip(*rows) turns rows into columns                                                                                                                    |   0.534 | s       |
| parse              | type inference and int/float conversion, all columns                                                                                                  |   0.594 | s       |
| parse_numeric      | of which numeric columns (regex on every cell + int/float)                                                                                            |   0.466 | s       |
| parse_string       | of which string columns (regex stops at the first cell)                                                                                               |   0.129 | s       |
| read_csv_total     | pz.read_csv end to end                                                                                                                                |   2.107 | s       |
| to_date            | str.to_date on trip_start_timestamp                                                                                                                   |   1.043 | s       |
| compute_total      | full compute (to_date + group_by + mean + sort)                                                                                                       |   1.167 | s       |
| file_mb            | taxi_500k.csv size on disk                                                                                                                            | 127     | MB      |
| cols_full_scan     | columns regex-scanned on every cell: trip_seconds trip_miles fare tips                                                                                |   4     | columns |
| cols_short_circuit | columns whose regex checks stopped at the first value (3 cells checked): trip_id taxi_id trip_start_timestamp trip_end_timestamp payment_type company |   6     | columns |

<!-- END GENERATED RESULTS -->

---

## Methodology & Caveats

* **Shared, idiomatic task definition ([`bench/tasks.py`](bench/tasks.py)):**
  * `pandas` uses `pd.to_datetime(..., format=FMT).dt.floor("D")` to stay in vectorized `datetime64` (avoiding `.dt.date`, which boxes Python `datetime.date` objects into an `object` array). With `pyarrow` installed, `pandas 3.1.2` uses `StringDtype(storage='pyarrow')`.
  * `pizzlies` uses `pz.col("trip_start_timestamp").str.to_date(FMT)` (`avg_miles_per_day.py` asserts exact equality with `.str.to_datetime(FMT).dt.date()`).
  * **Full 10-column CSV read:** `pizzlies.read_csv` does not support `usecols` / column projection, so neither library projects columns during `read_csv` to keep the I/O and parsing workload identical.
* **Clean heap between in-process runs ([`bench/avg_miles_per_day.py`](bench/avg_miles_per_day.py)):** Each timing loop runs 1 untimed warm-up + 5 timed runs. Between runs, previous frames/results are dropped and `gc.collect()` executes *outside* the timer so deallocating the previous iteration's ~5M Python objects never lands inside the next run's read timer, while Python's cyclic GC remains enabled during timed execution as in normal usage.
* **Interleaved fresh-process runs ([`bench/run_e2e.py`](bench/run_e2e.py)):** Each measurement spawns a fresh `python` subprocess (`startup + import + read + compute + exit`), alternating `pandas` and `pizzlies` run-by-run after an untimed cache warm-up (`n = 10`).
* **Memory metrics ([`bench/mem_avg_miles_per_day.py`](bench/mem_avg_miles_per_day.py), [`bench/run_memory.py`](bench/run_memory.py)):**
  * **Peak RSS (`*_rss_mb`, median of 3 fresh processes)** from `ru_maxrss` is the cross-library headline memory metric (`1 MB = 10^6 bytes`).
  * **`tracemalloc` (`*_read_tm_mb`, `*_compute_tm_mb`)** is measured *after* pre-importing the library (`compute` reports peak extra allocations above the resident DataFrame). Because `tracemalloc` only observes Python's `PyMem` allocator and misses `pandas`'s C/NumPy/Arrow buffers, `tracemalloc` columns only compare `read` vs. `compute` *within* one library-never `pandas` against `pizzlies`.
* **Bundled compressed dataset & determinism ([`data/taxi_500k.csv.xz`](data/taxi_500k.csv.xz), [`bench/fetch_data.py`](bench/fetch_data.py)):** The 500,000-row source CSV (127 MB uncompressed) from City of Chicago Socrata dataset `ajtu-isnz` (`trip_start_timestamp < '2026-12-01T00:00:00'`, ordered by SHA-1 `trip_id`) is included directly in the repository as an 18.9 MB LZMA archive (`data/taxi_500k.csv.xz`). Because every smaller file (`1k`-`200k`) is the first $n$ rows of `taxi_500k.csv`, `fetch_data.py` reconstructs all 14 nested slices offline in ~1.2 seconds using Python's built-in `lzma` module and verifies every file against [`data/MANIFEST.sha256`](data/MANIFEST.sha256).

---

## Repository Structure

| File | Purpose |
| :--- | :--- |
| [`run.sh`](run.sh) | Turnkey reproduction runner (`.venv` bootstrap, offline `.xz` unpack + SHA-256 check, benchmarks, report generation) |
| [`requirements.txt`](requirements.txt) | Pinned Python 3.11 dependencies (`pandas 3.1.2`, `pizzlies 0.3.0`, `pyarrow 26.0.1`, `narwhals 2.31.0`) |
| [`data/taxi_500k.csv.xz`](data/taxi_500k.csv.xz) | Bundled 18.9 MB LZMA-compressed 500k-row Chicago Taxi Trips CSV (reconstructs all 14 slices offline) |
| [`data/MANIFEST.sha256`](data/MANIFEST.sha256) | SHA-256 digests for all 14 unpacked CSV slices (`taxi_1k.csv` .. `taxi_500k.csv`) |
| [`bench/tasks.py`](bench/tasks.py) | Single source of truth for the `pandas` and `pizzlies` read/compute functions |
| [`bench/fetch_data.py`](bench/fetch_data.py) | Unpacks `data/taxi_500k.csv.xz` (or refreshes from Socrata), cuts slices, and verifies SHA-256 checksums |
| [`bench/avg_miles_per_day.py`](bench/avg_miles_per_day.py) | In-process benchmark + numerical equivalence check → `bench/results_avg_miles_per_day.csv` |
| [`bench/e2e_avg_miles_per_day.py`](bench/e2e_avg_miles_per_day.py) | Single fresh-process worker driven by `bench/run_e2e.py` |
| [`bench/run_e2e.py`](bench/run_e2e.py) | Interleaved fresh-process & break-even runner → `results_e2e.csv`, `results_e2e_breakeven.csv` |
| [`bench/mem_avg_miles_per_day.py`](bench/mem_avg_miles_per_day.py) | Single fresh-process RSS / `tracemalloc` worker driven by `bench/run_memory.py` |
| [`bench/run_memory.py`](bench/run_memory.py) | Fresh-process memory runner across 14 file sizes + baselines → `bench/results_memory.csv` |
| [`bench/profile_read.py`](bench/profile_read.py) | Profiles `pizzlies.read_csv` internal stages & regex short-circuiting → `bench/results_read_profile.csv` |
| [`bench/make_report.py`](bench/make_report.py) | Computes break-evens/regressions, writes `summary.json`, SVG charts, `bench/report.md`, and `README.md` |
| [`LICENSE`](LICENSE) | MIT License |

---

## License

MIT License - Copyright (c) 2026 Jon Allen. See [`LICENSE`](LICENSE) for details.
