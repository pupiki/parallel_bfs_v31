from pathlib import Path
import argparse
import random


ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(
        description="Generate a random undirected graph for BFS experiments"
    )

    parser.add_argument("--vertices", type=int, default=500_000)
    parser.add_argument("--edges", type=int, default=2_000_000)
    parser.add_argument("--seed", type=int, default=31)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("experiments/graphs/random_500k_2m.graph")
    )

    args = parser.parse_args()

    n = args.vertices
    m = args.edges

    if n <= 0:
        parser.error("Number of vertices must be positive")

    if m < 0 or m > n * (n - 1) // 2:
        parser.error("Invalid number of edges for a simple undirected graph")

    output = args.output
    if not output.is_absolute():
        output = ROOT / output

    output.parent.mkdir(parents=True, exist_ok=True)

    rng = random.Random(args.seed)
    edges = set()

    print(f"Generating graph: N={n}, M={m}, seed={args.seed}")

    while len(edges) < m:
        u = rng.randrange(n)
        v = rng.randrange(n - 1)

        if v >= u:
            v += 1

        if u > v:
            u, v = v, u

        edges.add((u, v))

    with output.open("w") as f:
        f.write(f"{n} {m} U 0\n")

        for u, v in sorted(edges):
            f.write(f"{u} {v}\n")

    print("Graph generated successfully!")
    print("Vertices:", n)
    print("Edges:", m)
    print("Average degree:", 2 * m / n)
    print("Graph type: undirected")
    print("Source vertex: 0")
    print("File:", output)
    print("Size:", output.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
