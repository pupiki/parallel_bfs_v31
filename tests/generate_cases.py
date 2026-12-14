from pathlib import Path
from collections import deque
import random

CASES = Path("tests/cases")
EXPECTED = Path("tests/expected")

CASES.mkdir(parents=True, exist_ok=True)
EXPECTED.mkdir(parents=True, exist_ok=True)


def reference_bfs(n, edges, directed, source):
    adj = [[] for _ in range(n)]

    for u, v in edges:
        adj[u].append(v)

        if not directed:
            adj[v].append(u)

    dist = [-1] * n
    dist[source] = 0

    q = deque([source])

    while q:
        u = q.popleft()

        for v in adj[u]:
            if dist[v] == -1:
                dist[v] = dist[u] + 1
                q.append(v)

    return dist


def save_case(name, n, edges, directed, source):
    graph_file = CASES / f"{name}.graph"
    answer_file = EXPECTED / f"{name}.ans"

    graph_type = "D" if directed else "U"

    with graph_file.open("w") as f:
        f.write(
            f"{n} {len(edges)} {graph_type} {source}\n"
        )

        for u, v in edges:
            f.write(f"{u} {v}\n")

    answer = reference_bfs(
        n, edges, directed, source
    )

    with answer_file.open("w") as f:
        for v, d in enumerate(answer):
            f.write(f"{v} {d}\n")

    print(f"Created: {name}")


# 1. Одна вершина
save_case(
    "01_single_vertex",
    1, [], False, 0
)

# 2. Цепочка
save_case(
    "02_path",
    8,
    [(i, i + 1) for i in range(7)],
    False, 0
)

# 3. Звезда
save_case(
    "03_star",
    6,
    [(0, i) for i in range(1, 6)],
    False, 0
)

# 4. Цикл и альтернативные пути
save_case(
    "04_cycles_multiple_paths",
    6,
    [
        (0, 1),
        (0, 2),
        (1, 3),
        (2, 3),
        (3, 4),
        (4, 5),
        (5, 0)
    ],
    False, 0
)

# 5. Несвязный граф
save_case(
    "05_disconnected",
    7,
    [(0, 1), (1, 2), (4, 5)],
    False, 0
)

# 6. Ориентированный граф
save_case(
    "06_directed",
    6,
    [(0, 1), (0, 2), (1, 3), (2, 3), (4, 2), (4, 5)],
    True, 0
)

# 7. Полный граф
save_case(
    "07_complete",
    5,
    [
        (u, v)
        for u in range(5)
        for v in range(u + 1, 5)
    ],
    False, 2
)

# 8. Граф без рёбер
save_case(
    "08_no_edges_nonzero_source",
    5, [], False, 3
)

# 9. Случайный граф
rng = random.Random(31)

n = 100
edges = [
    (u, v)
    for u in range(n)
    for v in range(u + 1, n)
    if rng.random() < 0.04
]

save_case(
    "09_random100",
    n, edges, False, 0
)

print("\nAll 9 test cases generated successfully.")
