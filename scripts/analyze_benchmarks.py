#!/usr/bin/env python3
"""Analyze Parallel BFS Pthreads/OpenMP benchmark measurements.

Input CSV columns: implementation,n,workers,time_s
Output: summary CSV and three standalone SVG plots beside the input file.
Uses only the Python standard library.
"""

from __future__ import annotations

import argparse
import csv
import html
import statistics
from collections import defaultdict
from pathlib import Path

IMPLEMENTATIONS = ("pthreads", "openmp_c")
THREAD_COUNTS = tuple(range(1, 49))
EXPECTED_RUNS = 3
EXPECTED_MEASUREMENTS = EXPECTED_RUNS * (1 + 2 * len(THREAD_COUNTS))
COLORS = {
    "pthreads": "#2563eb",
    "openmp_c": "#16a34a",
    "seq_c": "#6b7280",
}


def load_samples(input_path: Path) -> tuple[dict[tuple[str, int], list[float]], int]:
    """Read and validate the raw CSV."""
    samples: dict[tuple[str, int], list[float]] = defaultdict(list)
    graph_sizes: set[int] = set()
    row_count = 0

    with input_path.open("r", newline="", encoding="utf-8") as csv_file:
        reader = csv.DictReader(csv_file)
        required = {"implementation", "n", "workers", "time_s"}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError(
                "CSV header must contain implementation,n,workers,time_s"
            )

        for line_number, row in enumerate(reader, start=2):
            try:
                implementation = row["implementation"].strip()
                graph_n = int(row["n"])
                workers = int(row["workers"])
                elapsed = float(row["time_s"])
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Invalid value at CSV line {line_number}: {exc}") from exc

            if not implementation or graph_n <= 0 or workers <= 0 or elapsed <= 0:
                raise ValueError(f"Empty or non-positive value at CSV line {line_number}")

            graph_sizes.add(graph_n)
            samples[(implementation, workers)].append(elapsed)
            row_count += 1

    if len(graph_sizes) != 1:
        raise ValueError(f"Expected one graph size, found: {sorted(graph_sizes)}")
    if row_count != EXPECTED_MEASUREMENTS:
        raise ValueError(
            f"Expected {EXPECTED_MEASUREMENTS} measurements, found {row_count}"
        )

    expected_keys = {("seq_c", 1)}
    expected_keys.update(
        (implementation, workers)
        for implementation in IMPLEMENTATIONS
        for workers in THREAD_COUNTS
    )
    actual_keys = set(samples)
    if actual_keys != expected_keys:
        missing = sorted(expected_keys - actual_keys)
        extra = sorted(actual_keys - expected_keys)
        raise ValueError(f"Unexpected benchmark keys. Missing: {missing}; extra: {extra}")

    for key in sorted(expected_keys):
        count = len(samples[key])
        if count != EXPECTED_RUNS:
            raise ValueError(
                f"{key[0]} with {key[1]} worker(s): "
                f"expected {EXPECTED_RUNS} runs, found {count}"
            )

    return samples, next(iter(graph_sizes))


def write_svg(
    output_path: Path,
    title: str,
    y_label: str,
    series: list[tuple[str, str, list[float], bool]],
) -> None:
    """Create a standalone SVG line chart."""
    width, height = 1100, 650
    left, top, right, bottom = 95, 85, 270, 95
    plot_right = width - right
    plot_bottom = height - bottom
    plot_width = plot_right - left
    plot_height = plot_bottom - top

    all_values = [value for _, _, values, _ in series for value in values]
    y_max = max(all_values, default=1.0) * 1.12
    if y_max <= 0:
        y_max = 1.0

    def x_pos(thread_count: int) -> float:
        return left + (thread_count - 1) / 47 * plot_width

    def y_pos(value: float) -> float:
        return plot_bottom - value / y_max * plot_height

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" '
        f'height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        '<style>text{font-family:Arial,Helvetica,sans-serif;fill:#222}</style>',
        f'<text x="{width / 2:.1f}" y="40" text-anchor="middle" '
        f'font-size="24" font-weight="bold">{html.escape(title)}</text>',
    ]

    # Horizontal grid lines and Y-axis labels.
    for tick in range(6):
        value = y_max * tick / 5
        y = y_pos(value)
        parts.append(
            f'<line x1="{left}" y1="{y:.2f}" x2="{plot_right}" '
            f'y2="{y:.2f}" stroke="#dddddd" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{left - 12}" y="{y + 5:.2f}" text-anchor="end" '
            f'font-size="13">{value:.4g}</text>'
        )

    # X-axis ticks.
    for tick in (1, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48):
        x = x_pos(tick)
        parts.append(
            f'<line x1="{x:.2f}" y1="{top}" x2="{x:.2f}" '
            f'y2="{plot_bottom}" stroke="#eeeeee" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{x:.2f}" y="{plot_bottom + 25}" '
            f'text-anchor="middle" font-size="13">{tick}</text>'
        )

    # Axes and axis labels.
    parts.extend(
        [
            f'<line x1="{left}" y1="{top}" x2="{left}" '
            f'y2="{plot_bottom}" stroke="#333333" stroke-width="2"/>',
            f'<line x1="{left}" y1="{plot_bottom}" x2="{plot_right}" '
            f'y2="{plot_bottom}" stroke="#333333" stroke-width="2"/>',
            f'<text x="{left + plot_width / 2:.1f}" y="{height - 28}" '
            f'text-anchor="middle" font-size="16">Number of threads</text>',
            f'<text x="25" y="{top + plot_height / 2:.1f}" '
            f'text-anchor="middle" font-size="16" '
            f'transform="rotate(-90 25 {top + plot_height / 2:.1f})">'
            f'{html.escape(y_label)}</text>',
        ]
    )

    # Lines and data markers.
    for label, color, values, dashed in series:
        if len(values) != len(THREAD_COUNTS):
            raise ValueError(f"Series {label!r} has an unexpected length")
        points = " ".join(
            f"{x_pos(thread_count):.2f},{y_pos(value):.2f}"
            for thread_count, value in zip(THREAD_COUNTS, values)
        )
        dash_attr = ' stroke-dasharray="9,6"' if dashed else ""
        parts.append(
            f'<polyline points="{points}" fill="none" stroke="{color}" '
            f'stroke-width="3"{dash_attr}/>'
        )
        if not dashed:
            for thread_count, value in zip(THREAD_COUNTS, values):
                parts.append(
                    f'<circle cx="{x_pos(thread_count):.2f}" '
                    f'cy="{y_pos(value):.2f}" r="3.2" fill="{color}"/>'
                )

    # Legend.
    legend_x = plot_right + 35
    legend_y = top + 25
    for index, (label, color, _values, dashed) in enumerate(series):
        y = legend_y + index * 34
        dash_attr = ' stroke-dasharray="9,6"' if dashed else ""
        parts.append(
            f'<line x1="{legend_x}" y1="{y}" x2="{legend_x + 32}" '
            f'y2="{y}" stroke="{color}" stroke-width="3"{dash_attr}/>'
        )
        parts.append(
            f'<text x="{legend_x + 42}" y="{y + 5}" font-size="14">'
            f'{html.escape(label)}</text>'
        )

    parts.append("</svg>")
    output_path.write_text("\n".join(parts), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Analyze the Parallel BFS Pthreads/OpenMP benchmark CSV."
    )
    parser.add_argument("input", help="Path to threads_raw_*.csv")
    args = parser.parse_args()

    input_path = Path(args.input)
    if not input_path.is_file():
        raise SystemExit(f"Input file not found: {input_path}")

    try:
        samples, graph_n = load_samples(input_path)
    except (OSError, ValueError) as exc:
        raise SystemExit(f"ERROR: {exc}") from exc

    baseline_samples = samples[("seq_c", 1)]
    baseline = statistics.median(baseline_samples)
    records: list[dict[str, int | float | str]] = []

    # Include the sequential baseline as one row in the summary.
    records.append(
        {
            "implementation": "seq_c",
            "workers": 1,
            "runs": len(baseline_samples),
            "median_time_s": baseline,
            "min_time_s": min(baseline_samples),
            "max_time_s": max(baseline_samples),
            "stdev_time_s": statistics.stdev(baseline_samples),
            "speedup": 1.0,
            "efficiency": 1.0,
        }
    )

    for implementation in IMPLEMENTATIONS:
        for workers in THREAD_COUNTS:
            values = samples[(implementation, workers)]
            median_time = statistics.median(values)
            speedup = baseline / median_time
            records.append(
                {
                    "implementation": implementation,
                    "workers": workers,
                    "runs": len(values),
                    "median_time_s": median_time,
                    "min_time_s": min(values),
                    "max_time_s": max(values),
                    "stdev_time_s": statistics.stdev(values),
                    "speedup": speedup,
                    "efficiency": speedup / workers,
                }
            )

    output_dir = input_path.parent
    run_id = input_path.stem.removeprefix("threads_raw_")
    summary_path = output_dir / f"threads_summary_{run_id}.csv"
    columns = [
        "implementation",
        "workers",
        "runs",
        "median_time_s",
        "min_time_s",
        "max_time_s",
        "stdev_time_s",
        "speedup",
        "efficiency",
    ]

    with summary_path.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=columns)
        writer.writeheader()
        for record in records:
            writer.writerow(
                {
                    key: f"{value:.9f}" if isinstance(value, float) else value
                    for key, value in record.items()
                }
            )

    lookup = {
        (str(record["implementation"]), int(record["workers"])): record
        for record in records
    }

    def series_values(implementation: str, field: str) -> list[float]:
        return [
            float(lookup[(implementation, workers)][field])
            for workers in THREAD_COUNTS
        ]

    plot_definitions = [
        (
            "time",
            "BFS execution time",
            "Time (seconds)",
            [
                ("Pthreads", COLORS["pthreads"], series_values("pthreads", "median_time_s"), False),
                ("OpenMP", COLORS["openmp_c"], series_values("openmp_c", "median_time_s"), False),
                ("Sequential baseline", COLORS["seq_c"], [baseline] * 48, True),
            ],
        ),
        (
            "speedup",
            "BFS speedup",
            "Speedup (times)",
            [
                ("Pthreads", COLORS["pthreads"], series_values("pthreads", "speedup"), False),
                ("OpenMP", COLORS["openmp_c"], series_values("openmp_c", "speedup"), False),
            ],
        ),
        (
            "efficiency",
            "BFS parallel efficiency",
            "Efficiency (speedup / workers)",
            [
                ("Pthreads", COLORS["pthreads"], series_values("pthreads", "efficiency"), False),
                ("OpenMP", COLORS["openmp_c"], series_values("openmp_c", "efficiency"), False),
            ],
        ),
    ]

    print(f"Graph vertices: {graph_n}")
    print(f"Sequential median: {baseline:.6f} seconds")
    print(f"Validated measurements: {EXPECTED_MEASUREMENTS}/{EXPECTED_MEASUREMENTS}")
    print(f"Summary CSV: {summary_path}")

    for suffix, title, y_label, series in plot_definitions:
        plot_path = output_dir / f"threads_{suffix}_{run_id}.svg"
        write_svg(plot_path, title, y_label, series)
        print(f"Graph: {plot_path}")

    for implementation in IMPLEMENTATIONS:
        best = min(
            (lookup[(implementation, workers)] for workers in THREAD_COUNTS),
            key=lambda row: float(row["median_time_s"]),
        )
        print(
            f"Best {implementation}: {best['workers']} threads, "
            f"median={float(best['median_time_s']):.6f} s, "
            f"speedup={float(best['speedup']):.2f}x"
        )

    print("Analysis completed successfully.")


if __name__ == "__main__":
    main()
