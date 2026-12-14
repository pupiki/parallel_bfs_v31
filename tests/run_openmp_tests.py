from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]

BIN = ROOT / "bin" / "bfs_openmp"
CASES = ROOT / "tests" / "cases"
EXPECTED = ROOT / "tests" / "expected"

threads = int(sys.argv[1]) if len(sys.argv) > 1 else 4

passed = 0
failed = 0

for graph in sorted(CASES.glob("*.graph")):

    answer_file = EXPECTED / f"{graph.stem}.ans"

    if not answer_file.exists():
        print(f"FAIL: missing {answer_file.name}")
        failed += 1
        continue

    result = subprocess.run(
        [str(BIN), str(graph), str(threads)],
        capture_output=True,
        text=True,
        timeout=120
    )

    if result.returncode != 0:
        print(f"FAIL: {graph.name}")
        print(result.stderr)
        failed += 1
        continue

    actual = [
        line.strip()
        for line in result.stdout.splitlines()
    ]

    expected = [
        line.strip()
        for line in answer_file.read_text().splitlines()
    ]

    if actual == expected:
        print(f"PASS: {graph.name}")
        passed += 1
    else:
        print(f"FAIL: {graph.name}")
        failed += 1

    if result.stderr:
        print(result.stderr.strip())

print("\n========== OPENMP SUMMARY ==========")
print(f"Threads: {threads}")
print(f"Passed: {passed}")
print(f"Failed: {failed}")
print(f"Total: {passed + failed}")

sys.exit(1 if failed else 0)
