from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]

BIN = ROOT / "bin" / "bfs_seq"
CASES = ROOT / "tests" / "cases"
EXPECTED = ROOT / "tests" / "expected"

passed = 0
failed = 0

for graph in sorted(CASES.glob("*.graph")):

    answer_file = EXPECTED / f"{graph.stem}.ans"

    result = subprocess.run(
        [str(BIN), str(graph)],
        capture_output=True,
        text=True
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

print("\n========== TEST SUMMARY ==========")
print(f"Passed: {passed}")
print(f"Failed: {failed}")
print(f"Total: {passed + failed}")

sys.exit(1 if failed else 0)
