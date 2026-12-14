import mpi4py

# BFS implementation does not use additional Python threads.
mpi4py.rc.thread_level = 'single'

from mpi4py import MPI
from pathlib import Path
import sys
import time


def read_graph(filename):
    """Чтение графа из файла."""

    with open(filename, "r") as f:

        header = f.readline().split()

        if len(header) != 4:
            raise ValueError("Invalid graph header")

        n = int(header[0])
        m = int(header[1])
        graph_type = header[2]
        source = int(header[3])

        if n <= 0 or m < 0:
            raise ValueError("Invalid graph size")

        if graph_type not in ("U", "D"):
            raise ValueError("Graph type must be U or D")

        if not 0 <= source < n:
            raise ValueError("Invalid source vertex")

        adj = [[] for _ in range(n)]

        for _ in range(m):

            line = f.readline().split()

            if len(line) != 2:
                raise ValueError("Invalid edge")

            u, v = map(int, line)

            if not (0 <= u < n and 0 <= v < n):
                raise ValueError("Invalid edge vertex")

            adj[u].append(v)

            if graph_type == "U" and u != v:
                adj[v].append(u)

    return n, adj, source


def parallel_bfs(filename):

    comm = MPI.COMM_WORLD

    rank = comm.Get_rank()
    size = comm.Get_size()

    # Все процессы читают одинаковый граф.
    local_error = None

    try:
        n, adj, source = read_graph(filename)
    except Exception as exc:
        local_error = str(exc)

    errors = comm.allgather(local_error)

    if any(error is not None for error in errors):

        if rank == 0:
            print(
                "Graph loading failed:",
                next(error for error in errors if error),
                file=sys.stderr
            )

        return 1

    # Инициализация расстояний.
    dist = [-1] * n
    dist[source] = 0

    frontier = [source]
    level = 0

    comm.Barrier()

    start = MPI.Wtime()

    # Обход графа по уровням.
    while frontier:

        local_new = set()

        # Каждый процесс получает свою часть frontier.
        for i in range(rank, len(frontier), size):

            u = frontier[i]

            for v in adj[u]:

                if dist[v] == -1:
                    local_new.add(v)

        # Обмен найденными вершинами.
        gathered = comm.allgather(local_new)

        # Объединение результатов всех процессов.
        candidates = set()

        for part in gathered:
            candidates.update(part)

        # Формирование следующего уровня.
        next_frontier = sorted(
            v for v in candidates
            if dist[v] == -1
        )

        for v in next_frontier:
            dist[v] = level + 1

        frontier = next_frontier
        level += 1

    elapsed = MPI.Wtime() - start

    # Берём время самого медленного процесса.
    max_time = comm.reduce(
        elapsed,
        op=MPI.MAX,
        root=0
    )

    write_error = 0

    # Результат записывает только процесс 0.
    if rank == 0:

        try:
            if len(sys.argv) == 3:
                with open(sys.argv[2], "w") as f:
                    for v, d in enumerate(dist):
                        f.write(f"{v} {d}\n")
            else:
                for v, d in enumerate(dist):
                    print(v, d)

            print(
                f"python_mpi,{n},{size},{max_time:.6f}",
                file=sys.stderr
            )

        except OSError as exc:
            print(f"Output error: {exc}", file=sys.stderr)
            write_error = 1

    write_error = comm.bcast(write_error, root=0)

    return write_error


def main():

    if len(sys.argv) not in (2, 3):

        if MPI.COMM_WORLD.Get_rank() == 0:
            print(
                "Usage: mpirun -np P python3 bfs_mpi.py "
                "graph_file [output_file]",
                file=sys.stderr
            )

        return 1

    return parallel_bfs(sys.argv[1])


if __name__ == "__main__":
    sys.exit(main())
