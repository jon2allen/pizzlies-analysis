"""Build summary.json, SVG charts, bench/report.md, and update README.md from bench CSVs.

Run from the project root:  .venv/bin/python bench/make_report.py

Break-evens:
  * speed: linear row axis -> linear interpolation in rows between adjacent points;
  * memory: log10 row axis -> interpolation in log10(rows), matching where the
    plotted line segments cross on a log-x chart.
Both headline figures round to the nearest 5k rows because run-to-run jitter
moves the exact crossing by a few thousand rows.
"""
import importlib.metadata as meta
import json
import math
import os
import platform
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
B = ROOT / "bench"
CHARTS = B / "charts"

BLUE = "#1f77b4"    # pandas
ORANGE = "#e66100"  # pizzlies
GRAY = "#6b7280"
GRID = "#e5e7eb"
TEXT = "#111827"

BEGIN_MARKER = "<!-- BEGIN GENERATED RESULTS -->"
END_MARKER = "<!-- END GENERATED RESULTS -->"


def crossing(n, a, b, log=False):
    """First n where b - a turns from <= 0 to > 0 (b starts cheaper, ends dearer)."""
    for i in range(1, len(n)):
        d0, d1 = a[i - 1] - b[i - 1], a[i] - b[i]
        if d0 >= 0 and d1 < 0:
            f = d0 / (d0 - d1)
            if log:
                return 10 ** (math.log10(n[i - 1]) + f * (math.log10(n[i]) - math.log10(n[i - 1])))
            return n[i - 1] + f * (n[i] - n[i - 1])
    return None


def round5k(x):
    return None if x is None else int(round(x / 5000) * 5000)


def ols(x, y):
    slope, icpt = np.polyfit(x, y, 1)
    return float(icpt), float(slope)


def _cmd_out(cmd):
    try:
        return subprocess.check_output(cmd, text=True, stderr=subprocess.DEVNULL).strip()
    except Exception:
        return ""


def machine_info():
    cpu = ""
    ram_bytes = None
    if sys.platform == "darwin":
        cpu = _cmd_out(["sysctl", "-n", "machdep.cpu.brand_string"])
        mem_s = _cmd_out(["sysctl", "-n", "hw.memsize"])
        if mem_s.isdigit():
            ram_bytes = int(mem_s)
    elif Path("/proc/cpuinfo").exists():
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if "model name" in line:
                cpu = line.split(":", 1)[1].strip()
                break
    if ram_bytes is None and hasattr(os, "sysconf"):
        try:
            ram_bytes = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
        except (ValueError, OSError):
            pass
    pkgs = {}
    for pkg in ("pandas", "pizzlies", "pyarrow", "narwhals", "numpy"):
        try:
            pkgs[pkg] = meta.version(pkg)
        except meta.PackageNotFoundError:
            pkgs[pkg] = "not installed"
    return {
        "os": f"{platform.system()} {platform.release()} ({platform.machine()})",
        "cpu": cpu or platform.processor() or platform.machine(),
        "ram_gb": round(ram_bytes / (1024**3), 1) if ram_bytes else None,
        "python": platform.python_version(),
        "packages": pkgs,
    }


def _svg_header(w, h, title):
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
        f'style="background:#ffffff;font-family:system-ui,-apple-system,sans-serif">',
        f"<title>{title}</title>",
        f'<rect width="{w}" height="{h}" fill="#ffffff" rx="8" stroke="#e5e7eb"/>',
    ]


def _legend(x, y, pd_ver, pz_ver):
    return [
        f'<rect x="{x}" y="{y - 9}" width="10" height="10" rx="2" fill="{BLUE}"/>',
        f'<text x="{x + 15}" y="{y}" font-size="12" fill="{TEXT}">pandas {pd_ver}</text>',
        f'<rect x="{x + 115}" y="{y - 9}" width="10" height="10" rx="2" fill="{ORANGE}"/>',
        f'<text x="{x + 130}" y="{y}" font-size="12" fill="{TEXT}">pizzlies {pz_ver}</text>',
    ]


def write_inproc_svg(inproc: pd.DataFrame, pd_ver: str, pz_ver: str):
    w, h = 760, 320
    left, right, top, bottom = 75, 730, 72, 275
    ylo, yhi = 0.0, 4.0  # log10(ms): 1 ms .. 10,000 ms

    def y_of(ms):
        v = max(math.log10(max(ms, 1.0)), ylo)
        return bottom - (v - ylo) / (yhi - ylo) * (bottom - top)

    out = _svg_header(w, h, "In-process Read CSV + compute (log scale)")
    out.append(f'<text x="{left}" y="28" font-size="15" font-weight="600" fill="{TEXT}">In-process: Read CSV + compute (median of 5 runs, log scale)</text>')
    out.extend(_legend(left, 50, pd_ver, pz_ver))

    for exp, label in [(0, "1 ms"), (1, "10 ms"), (2, "100 ms"), (3, "1 s"), (4, "10 s")]:
        yy = bottom - (exp - ylo) / (yhi - ylo) * (bottom - top)
        out.append(f'<line x1="{left}" y1="{yy:.1f}" x2="{right}" y2="{yy:.1f}" stroke="{GRID}" stroke-width="1"/>')
        out.append(f'<text x="{left - 10}" y="{yy + 4:.1f}" text-anchor="end" font-size="11" fill="{GRAY}">{label}</text>')

    n = len(inproc)
    slot = (right - left) / n
    bw = 34
    for idx, row in enumerate(inproc.itertuples()):
        cx = left + slot * (idx + 0.5)
        for dx, val, color in [(-bw - 3, row.pandas_total_ms, BLUE), (3, row.pizzlies_total_ms, ORANGE)]:
            yy = y_of(val)
            bh = max(bottom - yy, 2.0)
            lbl = f"{val / 1000:.2f}s" if val >= 1000 else f"{val:.1f}ms"
            out.append(f'<rect x="{cx + dx:.1f}" y="{yy:.1f}" width="{bw}" height="{bh:.1f}" rx="3" fill="{color}"/>')
            out.append(f'<text x="{cx + dx + bw / 2:.1f}" y="{yy - 6:.1f}" text-anchor="middle" font-size="11" fill="{TEXT}">{lbl}</text>')
        lbl_rows = f"{row.rows // 1000}k rows"
        out.append(f'<text x="{cx:.1f}" y="{bottom + 20}" text-anchor="middle" font-size="12" fill="{TEXT}">{lbl_rows}</text>')

    out.append("</svg>\n")
    (CHARTS / "inproc.svg").write_text("\n".join(out))


def write_e2e_breakeven_svg(be: pd.DataFrame, sx, sx_round, pd_ver: str, pz_ver: str):
    w, h = 760, 320
    left, right, top, bottom = 75, 705, 72, 275
    xmin, xmax = float(be["rows"].min()), float(be["rows"].max())
    ymax = math.ceil(max(be["pandas_ms"].max(), be["pizzlies_ms"].max()) / 50.0) * 50.0

    x_of = lambda r: left + (r - xmin) / (xmax - xmin) * (right - left)
    y_of = lambda ms: bottom - (ms / ymax) * (bottom - top)

    out = _svg_header(w, h, "End-to-end speed break-even")
    out.append(f'<text x="{left}" y="28" font-size="15" font-weight="600" fill="{TEXT}">Fresh-process total wall time: speed break-even (median of 10 runs)</text>')
    out.extend(_legend(left, 50, pd_ver, pz_ver))

    step_y = 50 if ymax <= 350 else 100
    for val in range(0, int(ymax) + 1, step_y):
        yy = y_of(val)
        out.append(f'<line x1="{left}" y1="{yy:.1f}" x2="{right}" y2="{yy:.1f}" stroke="{GRID}"/>')
        out.append(f'<text x="{left - 10}" y="{yy + 4:.1f}" text-anchor="end" font-size="11" fill="{GRAY}">{val} ms</text>')

    for r in be["rows"]:
        xx = x_of(r)
        out.append(f'<text x="{xx:.1f}" y="{bottom + 20}" text-anchor="middle" font-size="11" fill="{GRAY}">{int(r)//1000}k</text>')

    if sx is not None and xmin <= sx <= xmax:
        cx = x_of(sx)
        out.append(f'<line x1="{cx:.1f}" y1="{top}" x2="{cx:.1f}" y2="{bottom}" stroke="{GRAY}" stroke-dasharray="4 3"/>')
        anchor = "end" if cx > (left + right) * 0.65 else "start"
        dx = -6 if anchor == "end" else 6
        out.append(f'<text x="{cx + dx:.1f}" y="{top + 14}" text-anchor="{anchor}" font-size="11" fill="{GRAY}">break-even ≈ {sx_round // 1000}k rows ({round(sx):,})</text>')

    for col, color in [("pandas_ms", BLUE), ("pizzlies_ms", ORANGE)]:
        pts = " ".join(f"{x_of(r):.1f},{y_of(v):.1f}" for r, v in zip(be["rows"], be[col]))
        out.append(f'<polyline fill="none" stroke="{color}" stroke-width="2.2" points="{pts}"/>')
        for r, v in zip(be["rows"], be[col]):
            out.append(f'<circle cx="{x_of(r):.1f}" cy="{y_of(v):.1f}" r="3.5" fill="{color}"/>')

    out.append("</svg>\n")
    (CHARTS / "e2e_breakeven.svg").write_text("\n".join(out))


def write_memory_svg(memf: pd.DataFrame, mx_log, mx_round, pd_ver: str, pz_ver: str):
    w, h = 760, 320
    left, right, top, bottom = 75, 705, 72, 275
    lmin, lmax = math.log10(memf["rows"].min()), math.log10(memf["rows"].max())
    ymax = math.ceil(max(memf["pandas_rss_mb"].max(), memf["pizzlies_rss_mb"].max()) / 100.0) * 100.0

    x_of = lambda r: left + (math.log10(r) - lmin) / (lmax - lmin) * (right - left)
    y_of = lambda mb: bottom - (mb / ymax) * (bottom - top)

    out = _svg_header(w, h, "Peak RSS memory break-even (log row axis)")
    out.append(f'<text x="{left}" y="28" font-size="15" font-weight="600" fill="{TEXT}">Fresh-process peak RSS: memory break-even (median of 3 runs, log row scale)</text>')
    out.extend(_legend(left, 50, pd_ver, pz_ver))

    step_y = 100 if ymax <= 500 else 200
    for val in range(0, int(ymax) + 1, step_y):
        yy = y_of(val)
        out.append(f'<line x1="{left}" y1="{yy:.1f}" x2="{right}" y2="{yy:.1f}" stroke="{GRID}"/>')
        out.append(f'<text x="{left - 10}" y="{yy + 4:.1f}" text-anchor="end" font-size="11" fill="{GRAY}">{val} MB</text>')

    for r in [1_000, 10_000, 35_000, 100_000, 200_000, 500_000]:
        if memf["rows"].min() <= r <= memf["rows"].max():
            xx = x_of(r)
            out.append(f'<text x="{xx:.1f}" y="{bottom + 20}" text-anchor="middle" font-size="11" fill="{GRAY}">{r // 1000}k</text>')

    if mx_log is not None and memf["rows"].min() <= mx_log <= memf["rows"].max():
        cx = x_of(mx_log)
        out.append(f'<line x1="{cx:.1f}" y1="{top}" x2="{cx:.1f}" y2="{bottom}" stroke="{GRAY}" stroke-dasharray="4 3"/>')
        out.append(f'<text x="{cx - 6:.1f}" y="{top + 14}" text-anchor="end" font-size="11" fill="{GRAY}">break-even ≈ {mx_round // 1000}k rows ({round(mx_log):,})</text>')

    for col, color in [("pandas_rss_mb", BLUE), ("pizzlies_rss_mb", ORANGE)]:
        pts = " ".join(f"{x_of(r):.1f},{y_of(v):.1f}" for r, v in zip(memf["rows"], memf[col]))
        out.append(f'<polyline fill="none" stroke="{color}" stroke-width="2.2" points="{pts}"/>')
        for r, v in zip(memf["rows"], memf[col]):
            out.append(f'<circle cx="{x_of(r):.1f}" cy="{y_of(v):.1f}" r="3" fill="{color}"/>')

    out.append("</svg>\n")
    (CHARTS / "memory_breakeven.svg").write_text("\n".join(out))


def _clean_table(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for col in out.columns:
        if col == "rows" and pd.api.types.is_float_dtype(out[col]):
            out[col] = [("" if pd.isna(v) else str(int(v))) for v in out[col]]
        elif pd.api.types.is_float_dtype(out[col]):
            out[col] = [("" if pd.isna(v) else f"{v:g}") for v in out[col]]
        else:
            out[col] = ["" if pd.isna(v) else str(v) for v in out[col]]
    return out


def render_results_markdown(summary: dict, tables: list, chart_prefix: str) -> str:
    env = summary["environment"]
    pkgs = env["packages"]
    ram_str = f", {env['ram_gb']} GB RAM" if env.get("ram_gb") else ""
    pd_fit = summary["e2e_fit"]["pandas"]
    pz_fit = summary["e2e_fit"]["pizzlies"]

    lines = [
        f"**Baseline environment:** `{env['cpu']}` ({env['os']}{ram_str}) · "
        f"Python `{env['python']}` · `pandas {pkgs['pandas']}` (`pyarrow {pkgs['pyarrow']}`) · "
        f"`pizzlies {pkgs['pizzlies']}` (`narwhals {pkgs['narwhals']}`)",
        "",
        "| Metric | Value | Notes |",
        "|:---|---:|:---|",
        f"| In-process speed (`1k` → `500k`) | **{summary['inproc_ratio_1k']}× → {summary['inproc_ratio_500k']}×** slower | `pandas` faster at every size once imported |",
        f"| Fresh-process speed break-even | **~{summary['speed_breakeven_rows']:,} rows** | Exact linear crossing: `{summary['speed_breakeven_rows_exact']:,}` (OLS fit: `{summary['speed_breakeven_rows_from_fit']:,}`) |",
        f"| Fresh-process linear fit (`10k`-`50k`) | `pandas`: `{pd_fit['fixed_ms']:.1f} + {pd_fit['per_1k_ms']:.2f} ms/1k` | `pizzlies`: `{pz_fit['fixed_ms']:.1f} + {pz_fit['per_1k_ms']:.2f} ms/1k` |",
        f"| Fresh-process peak RSS break-even | **~{summary['memory_breakeven_rows']:,} rows** | Log-axis crossing: `{summary['memory_breakeven_rows_exact_log']:,}` (linear: `{summary['memory_breakeven_rows_exact_linear']:,}`) |",
        f"| Peak RSS growth per row | `pandas`: `{summary['rss_kb_per_row']['pandas']:.2f} KB/row` | `pizzlies`: `{summary['rss_kb_per_row']['pizzlies']:.2f} KB/row` (decimal KB = $10^3$ B) |",
        f"| `pizzlies` 500k read breakdown | `{summary['pizzlies_read_s_500k']:.3f} s` (`{summary['pizzlies_peak_rss_over_file_500k']}×` file size RSS) | `csv.reader` share: `{summary['pizzlies_csv_reader_share'] * 100:.1f}%` |",
        f"| Numerical result agreement | **`all_match = {summary['all_match']}`** | Same calendar days and daily means within `1e-9` on all files |",
        "",
        f"![In-process timings]({chart_prefix}inproc.svg)",
        "",
        f"![Fresh-process speed break-even]({chart_prefix}e2e_breakeven.svg)",
        "",
        f"![Fresh-process peak RSS memory break-even]({chart_prefix}memory_breakeven.svg)",
    ]
    for title, df in tables:
        lines += ["", f"### {title}", "", _clean_table(df).to_markdown(index=False)]
    return "\n".join(lines)


def main():
    CHARTS.mkdir(parents=True, exist_ok=True)
    inproc = pd.read_csv(B / "results_avg_miles_per_day.csv")
    e2e = pd.read_csv(B / "results_e2e.csv")
    be = pd.read_csv(B / "results_e2e_breakeven.csv").sort_values("rows")
    mem = pd.read_csv(B / "results_memory.csv")
    prof = pd.read_csv(B / "results_read_profile.csv").set_index("id")
    memf = mem[mem["rows"].notna()].astype({"rows": int}).sort_values("rows")

    sx = crossing(be["rows"].tolist(), be["pandas_ms"].tolist(), be["pizzlies_ms"].tolist())
    mx_log = crossing(
        memf["rows"].tolist(), memf["pandas_rss_mb"].tolist(), memf["pizzlies_rss_mb"].tolist(), log=True
    )
    mx_lin = crossing(
        memf["rows"].tolist(), memf["pandas_rss_mb"].tolist(), memf["pizzlies_rss_mb"].tolist()
    )
    fits = {
        lib: dict(zip(("fixed_ms", "per_1k_ms"), ols(be["rows"] / 1000, be[f"{lib}_ms"])))
        for lib in ("pandas", "pizzlies")
    }
    fit_cross = (
        (fits["pandas"]["fixed_ms"] - fits["pizzlies"]["fixed_ms"])
        / (fits["pizzlies"]["per_1k_ms"] - fits["pandas"]["per_1k_ms"])
        * 1000
    )
    mem_slope = {
        lib: ols(memf["rows"], memf[f"{lib}_rss_mb"])[1] * 1000  # decimal KB/row
        for lib in ("pandas", "pizzlies")
    }
    big = inproc.set_index("file").loc["taxi_500k"]
    rss500 = memf.set_index("file").loc["taxi_500k"]
    env = machine_info()

    summary = {
        "environment": env,
        "speed_breakeven_rows_exact": None if sx is None else round(sx),
        "speed_breakeven_rows": round5k(sx),
        "speed_breakeven_rows_from_fit": round(fit_cross),
        "memory_breakeven_rows_exact_log": None if mx_log is None else round(mx_log),
        "memory_breakeven_rows_exact_linear": None if mx_lin is None else round(mx_lin),
        "memory_breakeven_rows": round5k(mx_log),
        "e2e_fit": {
            k: {"fixed_ms": round(v["fixed_ms"], 2), "per_1k_ms": round(v["per_1k_ms"], 3)}
            for k, v in fits.items()
        },
        "rss_kb_per_row": {k: round(v, 3) for k, v in mem_slope.items()},
        "inproc_ratio_500k": float(big["ratio_total"]),
        "inproc_ratio_1k": float(inproc.set_index("file").loc["taxi_1k", "ratio_total"]),
        "pizzlies_peak_rss_over_file_500k": round(rss500["pizzlies_rss_mb"] / rss500["file_mb"], 2),
        "pizzlies_read_s_500k": float(prof.loc["read_csv_total", "value"]),
        "pizzlies_csv_reader_share": round(
            prof.loc["csv_reader", "value"] / prof.loc["read_csv_total", "value"], 3
        ),
        "all_match": bool((inproc["match"] == "yes").all()),
    }
    (B / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")

    pd_ver = env["packages"]["pandas"]
    pz_ver = env["packages"]["pizzlies"]
    write_inproc_svg(inproc, pd_ver, pz_ver)
    write_e2e_breakeven_svg(be, sx, summary["speed_breakeven_rows"], pd_ver, pz_ver)
    write_memory_svg(memf, mx_log, summary["memory_breakeven_rows"], pd_ver, pz_ver)

    tables = [
        ("In process (ms, median of 5)", inproc),
        ("End to end and import (ms, median of 10)", e2e),
        ("End-to-end break-even runs (ms, 10 runs each)", be),
        (
            "Memory (MB = 10^6 B; RSS = median of 3 fresh processes; "
            "*_tm_* = Python-allocator tracemalloc above import, not cross-library comparable)",
            mem,
        ),
        ("pizzlies read profile, taxi_500k", prof.reset_index()),
    ]

    report_body = render_results_markdown(summary, tables, chart_prefix="charts/")
    (B / "report.md").write_text(
        "# pizzlies vs pandas: average trip_miles per day\n\n"
        "Generated by `bench/make_report.py` from `bench/results_*.csv`.\n\n"
        + report_body
        + "\n"
    )

    readme_path = ROOT / "README.md"
    if readme_path.exists():
        text = readme_path.read_text()
        if BEGIN_MARKER in text and END_MARKER in text:
            before = text.split(BEGIN_MARKER, 1)[0]
            after = text.split(END_MARKER, 1)[1]
            readme_body = render_results_markdown(summary, tables, chart_prefix="bench/charts/")
            readme_path.write_text(
                f"{before}{BEGIN_MARKER}\n\n{readme_body}\n\n{END_MARKER}{after}"
            )

    print(json.dumps(summary, indent=2))
    print("Saved bench/summary.json, bench/charts/*.svg, bench/report.md, and updated README.md")


if __name__ == "__main__":
    main()
