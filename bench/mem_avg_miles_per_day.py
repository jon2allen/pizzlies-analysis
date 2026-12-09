"""Memory footprint of avg trip_miles per day, one library per fresh process.

Usage: python bench/mem_avg_miles_per_day.py <rss|trace> <pandas|pizzlies|none> [csv path] [import-only]
  rss   : peak RSS in bytes (ru_maxrss; bytes on macOS, KiB on Linux) after the work.
          This is the headline, cross-library memory metric.
  trace : tracemalloc peaks for the read step (after library import), and for the
          compute step's own allocations above the frame already resident.
          tracemalloc sees only Python's allocator: it misses NumPy/Arrow buffers
          that pandas allocates in C, so these figures are NOT comparable between
          libraries; use them only to compare steps within one library.
Prints one JSON line. Driven by bench/run_memory.py.
"""
import json
import resource
import sys

from tasks import LIBS

mode, lib = sys.argv[1], sys.argv[2]
path = sys.argv[3] if len(sys.argv) > 3 else None
import_only = len(sys.argv) > 4 and sys.argv[4] == "import-only"

if mode == "trace":
    import tracemalloc


def peak_rss():
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return rss if sys.platform == "darwin" else rss * 1024


out = {}
if lib != "none":
    read, compute = LIBS[lib]
    if import_only:
        __import__(lib)
    else:
        if mode == "trace":
            # Pre-import before starting tracemalloc so read_peak measures
            # read_csv() itself rather than module import allocations.
            __import__(lib)
            tracemalloc.start()
            df = read(path)
            out["read_peak"] = tracemalloc.get_traced_memory()[1]
            resident = tracemalloc.get_traced_memory()[0]  # df itself
            tracemalloc.reset_peak()
            res = compute(df)
            out["compute_extra_peak"] = tracemalloc.get_traced_memory()[1] - resident
            tracemalloc.stop()
        else:
            df = read(path)
            res = compute(df)
        out["days"] = len(res)
        if lib == "pandas":
            out["str_dtype"] = str(df["company"].dtype)
            out["str_storage"] = getattr(df["company"].dtype, "storage", None)

if mode == "rss":
    out["peak_rss"] = peak_rss()
print(json.dumps(out))
