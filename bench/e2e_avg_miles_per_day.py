"""End-to-end run: import one library, read CSV, avg trip_miles per day, print day count.

Usage: python bench/e2e_avg_miles_per_day.py <pandas|pizzlies> <csv path>
Driven by bench/run_e2e.py; the import happens inside tasks' functions.
"""
import sys

from tasks import LIBS

lib, path = sys.argv[1], sys.argv[2]
if lib not in LIBS:
    sys.exit(f"unknown library: {lib}")
read, compute = LIBS[lib]
print(len(compute(read(path))))
