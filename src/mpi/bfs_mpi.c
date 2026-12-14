#include "graph.h"

#include <mpi.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>

int main(int argc, char **argv) {

    MPI_Init(&argc, &argv);

    int rank, size;

    MPI_Comm_rank(MPI_COMM_WORLD, &rank);
    MPI_Comm_size(MPI_COMM_WORLD, &size);

    if (argc < 2 || argc > 3) {
        if (rank == 0) {
            fprintf(stderr,
                    "Usage: %s graph_file [output_file]\n",
                    argv[0]);
        }

        MPI_Finalize();
        return 1;
    }

    /* Каждый процесс читает полную копию графа. */
    Graph g;
    char error[256] = {0};

    int read_status =
        graph_read(argv[1], &g, error, sizeof(error));

    int local_error = (read_status != 0);
    int global_error = 0;

    MPI_Allreduce(
        &local_error,
        &global_error,
        1,
        MPI_INT,
        MPI_MAX,
        MPI_COMM_WORLD
    );

    if (global_error) {

        if (rank == 0) {
            fprintf(stderr, "Graph loading failed: %s\n",
                    local_error ? error :
                    "Error on another MPI process");
        }

        if (!read_status)
            graph_free(&g);

        MPI_Finalize();
        return 1;
    }

    /*
     * Полный массив расстояний хранится на каждом процессе.
     * Frontier также одинаков у всех процессов.
     */
    int *dist = malloc((size_t)g.n * sizeof(int));

    int *frontier = malloc((size_t)g.n * sizeof(int));

    int *next_frontier =
        malloc((size_t)g.n * sizeof(int));

    /*
     * Локальный и общий массивы обнаруженных вершин.
     */
    int *local_new = calloc((size_t)g.n, sizeof(int));

    int *global_new = malloc((size_t)g.n * sizeof(int));

    int allocation_error =
        (!dist || !frontier || !next_frontier ||
         !local_new || !global_new);

    int global_allocation_error = 0;

    MPI_Allreduce(
        &allocation_error,
        &global_allocation_error,
        1,
        MPI_INT,
        MPI_MAX,
        MPI_COMM_WORLD
    );

    if (global_allocation_error) {

        if (rank == 0)
            fprintf(stderr, "Memory allocation failed\n");

        free(dist);
        free(frontier);
        free(next_frontier);
        free(local_new);
        free(global_new);

        graph_free(&g);

        MPI_Finalize();
        return 1;
    }

    /* Начальная инициализация BFS. */
    for (int i = 0; i < g.n; i++)
        dist[i] = -1;

    dist[g.source] = 0;

    frontier[0] = g.source;

    size_t frontier_size = 1;

    int level = 0;

    MPI_Barrier(MPI_COMM_WORLD);

    double start_time = MPI_Wtime();

    /*
     * Level-Synchronous BFS.
     * Каждый MPI-процесс обрабатывает свою часть frontier.
     */
    while (frontier_size > 0) {

        memset(local_new, 0,
               (size_t)g.n * sizeof(int));

        /*
         * Распределение позиций текущего уровня:
         * процесс rank обрабатывает rank, rank+size, ...
         */
        for (size_t i = (size_t)rank;
             i < frontier_size;
             i += (size_t)size) {

            int u = frontier[i];

            for (size_t j = g.offset[u];
                 j < g.offset[u + 1]; j++) {

                int v = g.adj[j];

                if (dist[v] == -1) {
                    local_new[v] = 1;
                }
            }
        }

        /*
         * Объединение результатов всех процессов.
         * Если хотя бы один процесс нашёл вершину,
         * global_new[v] будет равен 1.
         */
        MPI_Allreduce(
            local_new,
            global_new,
            g.n,
            MPI_INT,
            MPI_MAX,
            MPI_COMM_WORLD
        );

        size_t next_size = 0;

        /*
         * Все процессы одинаково формируют следующий уровень.
         */
        for (int v = 0; v < g.n; v++) {

            if (dist[v] == -1 && global_new[v]) {

                dist[v] = level + 1;

                next_frontier[next_size++] = v;
            }
        }

        /* Меняем текущий и следующий уровни местами. */
        int *temp = frontier;
        frontier = next_frontier;
        next_frontier = temp;

        frontier_size = next_size;

        level++;
    }

    MPI_Barrier(MPI_COMM_WORLD);

    double local_time = MPI_Wtime() - start_time;
    double max_time = 0.0;

    /*
     * Общее время параллельного алгоритма определяется
     * по самому медленному процессу.
     */
    MPI_Reduce(
        &local_time,
        &max_time,
        1,
        MPI_DOUBLE,
        MPI_MAX,
        0,
        MPI_COMM_WORLD
    );

    int write_error = 0;

    /* Вывод результата выполняет только процесс 0. */
    if (rank == 0) {

        FILE *out = stdout;

        if (argc == 3) {
            out = fopen(argv[2], "w");

            if (!out) {
                perror("Cannot open output file");
                write_error = 1;
            }
        }

        if (!write_error) {

            for (int i = 0; i < g.n; i++) {
                fprintf(out, "%d %d\n", i, dist[i]);
            }

            if (out != stdout)
                fclose(out);
        }

        fprintf(stderr,
                "mpi_c,%d,%d,%.6f\n",
                g.n, size, max_time);
    }

    MPI_Bcast(
        &write_error,
        1,
        MPI_INT,
        0,
        MPI_COMM_WORLD
    );

    free(dist);
    free(frontier);
    free(next_frontier);
    free(local_new);
    free(global_new);

    graph_free(&g);

    MPI_Finalize();

    return write_error ? 1 : 0;
}
