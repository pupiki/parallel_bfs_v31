#!/usr/bin/env python3
"""Analyze one-node and two-node Parallel BFS MPI benchmark CSV files.

Uses only the Python standard library. Produces a combined summary CSV and
SVG charts for one-node scaling and the two-node 112-rank run.
"""

from __future__ import annotations

import argparse
import csv
import html
import statistics
from collections import defaultdict
from pathlib import Path

ONE_NODE_COUNTS = (1, 2, 4, 8, 16, 24, 32, 48, 64, 80, 96)
IMPLEMENTATIONS = ("mpi_c", "python_mpi")
COLORS = {"mpi_c": "#2563eb", "python_mpi": "#16a34a", "seq_c": "#6b7280"}


def load_csv(path: Path) -> tuple[dict[tuple[str, int], list[float]], int]:
    if not path.is_file():
        raise ValueError(f"Input file not found: {path}")

    samples: dict[tuple[str, int], list[float]] = defaultdict(list)
    graph_sizes: set[int] = set()
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        required = {"implementation", "n", "workers", "time_s"}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError(f"Invalid CSV header in {path}")
        for line_no, row in enumerate(reader, start=2):
            try:
                impl = row["implementation"].strip()
                n = int(row["n"])
                workers = int(row["workers"])
                elapsed = float(row["time_s"])
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Invalid data at {path}:{line_no}: {exc}") from exc
            if impl not in {"seq_c", *IMPLEMENTATIONS}:
                raise ValueError(f"Unknown implementation {impl!r} in {path}:{line_no}")
            if n <= 0 or workers <= 0 or elapsed <= 0:
                raise ValueError(f"Non-positive value at {path}:{line_no}")
            graph_sizes.add(n)
            samples[(impl, workers)].append(elapsed)

    if len(graph_sizes) != 1:
        raise ValueError(f"Expected one graph size in {path}, got {sorted(graph_sizes)}")
    return samples, graph_sizes.pop()


def validate_dataset(samples, expected_counts, path: Path) -> None:
    expected = {("seq_c", 1): 3}
    for workers in expected_counts:
        for impl in IMPLEMENTATIONS:
            expected[(impl, workers)] = 3

    actual_keys = set(samples)
    expected_keys = set(expected)
    if actual_keys != expected_keys:
        missing = sorted(expected_keys - actual_keys)
        extra = sorted(actual_keys - expected_keys)
        raise ValueError(f"Unexpected configurations in {path}; missing={missing}, extra={extra}")
    for key, count in expected.items():
        actual = len(samples[key])
        if actual != count:
            raise ValueError(f"{path}: {key} has {actual} runs, expected {count}")


def record(placement, implementation, workers, values, baseline):
    med = statistics.median(values)
    speedup = baseline / med
    return {
        "placement": placement,
        "implementation": implementation,
        "workers": workers,
        "runs": len(values),
        "median_time_s": med,
        "min_time_s": min(values),
        "max_time_s": max(values),
        "stdev_time_s": statistics.stdev(values) if len(values) > 1 else 0.0,
        "seq_baseline_median_s": baseline,
        "speedup": speedup,
        "efficiency": speedup / workers,
    }


def write_line_svg(path: Path, title: str, y_label: str, x_values, series) -> None:
    width, height = 1000, 620
    left, top, right, bottom = 90, 85, 235, 90
    plot_right, plot_bottom = width - right, height - bottom
    plot_w, plot_h = plot_right - left, plot_bottom - top
    all_y = [v for item in series for v in item["values"]]
    ymax = max(all_y) * 1.15 if all_y else 1.0
    if ymax <= 0:
        ymax = 1.0
    xmin, xmax = min(x_values), max(x_values)

    def xp(x):
        return left + ((x - xmin) / (xmax - xmin) if xmax != xmin else 0.5) * plot_w

    def yp(y):
        return plot_bottom - (y / ymax) * plot_h

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        f'<text x="{width/2}" y="38" text-anchor="middle" font-size="22" font-family="Arial" font-weight="bold">{html.escape(title)}</text>',
    ]
    for i in range(6):
        val = ymax * i / 5
        y = yp(val)
        out.append(f'<line x1="{left}" y1="{y:.2f}" x2="{plot_right}" y2="{y:.2f}" stroke="#dddddd"/>')
        out.append(f'<text x="{left-12}" y="{y+5:.2f}" text-anchor="end" font-size="12" font-family="Arial">{val:.3f}</text>')
    ticks = sorted(set([xmin, xmax] + [x for x in x_values if x in {1, 2, 4, 8, 16, 24, 32, 48, 64, 80, 96}]))
    for x in ticks:
        px = xp(x)
        out.append(f'<line x1="{px:.2f}" y1="{top}" x2="{px:.2f}" y2="{plot_bottom}" stroke="#eeeeee"/>')
        out.append(f'<text x="{px:.2f}" y="{plot_bottom+24}" text-anchor="middle" font-size="12" font-family="Arial">{x}</text>')
    out.append(f'<line x1="{left}" y1="{top}" x2="{left}" y2="{plot_bottom}" stroke="#333" stroke-width="2"/>')
    out.append(f'<line x1="{left}" y1="{plot_bottom}" x2="{plot_right}" y2="{plot_bottom}" stroke="#333" stroke-width="2"/>')
    out.append(f'<text x="{left+plot_w/2}" y="{height-28}" text-anchor="middle" font-size="15" font-family="Arial">Number of MPI processes</text>')
    out.append(f'<text x="24" y="{top+plot_h/2}" text-anchor="middle" font-size="15" font-family="Arial" transform="rotate(-90 24 {top+plot_h/2})">{html.escape(y_label)}</text>')

    for item in series:
        pts = " ".join(f"{xp(x):.2f},{yp(y):.2f}" for x, y in zip(x_values, item["values"]))
        dash = ' stroke-dasharray="8,5"' if item.get("dash") else ""
        out.append(f'<polyline points="{pts}" fill="none" stroke="{item["color"]}" stroke-width="3"{dash}/>')
        if not item.get("dash"):
            for x, y in zip(x_values, item["values"]):
                out.append(f'<circle cx="{xp(x):.2f}" cy="{yp(y):.2f}" r="3.5" fill="{item["color"]}"/>')

    for i, item in enumerate(series):
        y = top + 25 + i * 32
        dash = ' stroke-dasharray="8,5"' if item.get("dash") else ""
        out.append(f'<line x1="790" y1="{y}" x2="825" y2="{y}" stroke="{item["color"]}" stroke-width="3"{dash}/>')
        out.append(f'<text x="835" y="{y+5}" font-size="13" font-family="Arial">{html.escape(item["label"])}</text>')
    out.append('</svg>')
    path.write_text("\n".join(out), encoding="utf-8")


def write_112_svg(path: Path, records, baseline: float) -> None:
    # Compact bar chart keeps the two-node point separate from the one-node curve.
    width, height = 900, 520
    left, top, right, bottom = 100, 80, 70, 90
    plot_right, plot_bottom = width - right, height - bottom
    plot_w, plot_h = plot_right - left, plot_bottom - top
    values = [baseline] + [r["median_time_s"] for r in records]
    ymax = max(values) * 1.18
    labels = ["Sequential", "C MPI (112)", "Python MPI (112)"]
    colors = [COLORS["seq_c"], COLORS["mpi_c"], COLORS["python_mpi"]]
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<text x="450" y="38" text-anchor="middle" font-size="22" font-family="Arial" font-weight="bold">112 MPI processes across two Cascade nodes</text>',
    ]
    for i in range(6):
        val = ymax * i / 5
        y = plot_bottom - val / ymax * plot_h
        out.append(f'<line x1="{left}" y1="{y:.2f}" x2="{plot_right}" y2="{y:.2f}" stroke="#ddd"/>')
        out.append(f'<text x="{left-10}" y="{y+5:.2f}" text-anchor="end" font-size="12">{val:.3f}</text>')
    bar_w, gap = 125, 70
    start = left + 65
    for i, (val, label, color) in enumerate(zip(values, labels, colors)):
        x = start + i * (bar_w + gap)
        h = val / ymax * plot_h
        y = plot_bottom - h
        out.append(f'<rect x="{x}" y="{y:.2f}" width="{bar_w}" height="{h:.2f}" fill="{color}"/>')
        out.append(f'<text x="{x+bar_w/2}" y="{y-10:.2f}" text-anchor="middle" font-size="13">{val:.4f} s</text>')
        out.append(f'<text x="{x+bar_w/2}" y="{plot_bottom+28}" text-anchor="middle" font-size="13">{html.escape(label)}</text>')
    out.append(f'<text x="{width/2}" y="{height-25}" text-anchor="middle" font-size="15">Median BFS time (seconds)</text>')
    out.append('</svg>')
    path.write_text("\n".join(out), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze Parallel BFS MPI benchmarks.")
    parser.add_argument("one_node_csv", type=Path)
    parser.add_argument("two_node_csv", type=Path)
    parser.add_argument("--output-dir", type=Path, default=Path("results/benchmarks"))
    args = parser.parse_args()

    one, n1 = load_csv(args.one_node_csv)
    two, n2 = load_csv(args.two_node_csv)
    if n1 != n2:
        raise ValueError(f"Graph sizes differ: {n1} vs {n2}")
    validate_dataset(one, ONE_NODE_COUNTS, args.one_node_csv)
    validate_dataset(two, (112,), args.two_node_csv)

    base1 = statistics.median(one[("seq_c", 1)])
    base2 = statistics.median(two[("seq_c", 1)])
    rows = [record("one_node", "seq_c", 1, one[("seq_c", 1)], base1)]
    rows.append(record("two_nodes", "seq_c", 1, two[("seq_c", 1)], base2))
    for p in ONE_NODE_COUNTS:
        for impl in IMPLEMENTATIONS:
            rows.append(record("one_node", impl, p, one[(impl, p)], base1))
    two_records = []
    for impl in IMPLEMENTATIONS:
        r = record("two_nodes", impl, 112, two[(impl, 112)], base2)
        rows.append(r)
        two_records.append(r)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    out_csv = args.output_dir / "mpi_summary_9602291_9603005.csv"
    fields = ["placement", "implementation", "workers", "runs", "median_time_s", "min_time_s", "max_time_s", "stdev_time_s", "seq_baseline_median_s", "speedup", "efficiency"]
    with out_csv.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: (f"{v:.9f}" if isinstance(v, float) else v) for k, v in row.items()})

    lookup = {(r["implementation"], r["workers"]): r for r in rows if r["placement"] == "one_node"}
    xvals = list(ONE_NODE_COUNTS)
    chart_specs = [
        ("mpi_single_time_9602291.svg", "One-node MPI execution time", "Time (seconds)", "median_time_s", base1, True),
        ("mpi_single_speedup_9602291.svg", "One-node MPI speedup", "Speedup", "speedup", 1.0, False),
        ("mpi_single_efficiency_9602291.svg", "One-node MPI efficiency", "Efficiency", "efficiency", None, False),
    ]
    for filename, title, ylabel, field, baseline_line, include_baseline in chart_specs:
        series = [
            {"label": "C MPI", "color": COLORS["mpi_c"], "values": [lookup[("mpi_c", p)][field] for p in xvals]},
            {"label": "Python MPI", "color": COLORS["python_mpi"], "values": [lookup[("python_mpi", p)][field] for p in xvals]},
        ]
        if include_baseline:
            series.append({"label": "Sequential", "color": COLORS["seq_c"], "values": [baseline_line] * len(xvals), "dash": True})
        if field in {"speedup", "efficiency"} and field == "speedup":
            series.append({"label": "No speedup (1x)", "color": COLORS["seq_c"], "values": [1.0] * len(xvals), "dash": True})
        write_line_svg(args.output_dir / filename, title, ylabel, xvals, series)

    write_112_svg(args.output_dir / "mpi_112_comparison_9603005.svg", two_records, base2)

    print(f"Graph vertices: {n1}")
    print(f"One-node sequential median: {base1:.6f} s")
    print(f"Two-node sequential median: {base2:.6f} s")
    print(f"Validated measurements: {sum(len(v) for v in one.values()) + sum(len(v) for v in two.values())}/78")
    print(f"Summary CSV: {out_csv}")
    print("Graphs:")
    for name in ("mpi_single_time_9602291.svg", "mpi_single_speedup_9602291.svg", "mpi_single_efficiency_9602291.svg", "mpi_112_comparison_9603005.svg"):
        print(f"  {args.output_dir / name}")

    for placement, source, baseline in (("one_node", one, base1), ("two_nodes", two, base2)):
        print(f"Best results ({placement}):")
        process_counts = ONE_NODE_COUNTS if placement == "one_node" else (112,)
        for impl in IMPLEMENTATIONS:
            best_p = min(process_counts, key=lambda p: statistics.median(source[(impl, p)]))
            best_t = statistics.median(source[(impl, best_p)])
            print(f"  {impl}: {best_p} processes, median={best_t:.6f} s, speedup={baseline/best_t:.3f}x")
    print("Analysis completed successfully.")


if __name__ == "__main__":
    main()
