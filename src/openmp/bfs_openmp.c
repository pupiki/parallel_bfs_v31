
#include "graph.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <stdatomic.h>
#include <omp.h>

typedef struct {
    int *data;
    size_t count;
    size_t capacity;
    int failed;
} LocalQueue;

/* Добавление вершины в локальную очередь потока */
static int push_local(LocalQueue *q, int v) {

    if (q->count == q->capacity) {

        size_t new_capacity =
            q->capacity ? q->capacity * 2 : 64;

        if (new_capacity > SIZE_MAX / sizeof(int))
            return -1;

        int *tmp = realloc(
            q->data,
            new_capacity * sizeof(int)
        );

        if (!tmp)
            return -1;

        q->data = tmp;
        q->capacity = new_capacity;
    }

    q->data[q->count++] = v;

    return 0;
}

static void free_queues(LocalQueue *queues, int count) {

    if (!queues)
        return;

    for (int i = 0; i < count; i++)
        free(queues[i].data);

    free(queues);
}

int main(int argc, char **argv) {

    if (argc < 3 || argc > 4) {
        fprintf(stderr,
                "Usage: %s graph_file threads [output_file]\n",
                argv[0]);
        return 1;
    }

    char *endptr = NULL;
    long requested_threads = strtol(argv[2], &endptr, 10);

    if (argv[2][0] == '\0' ||
        *endptr != '\0' ||
        requested_threads < 1 ||
        requested_threads > 4096) {

        fprintf(stderr, "Invalid thread count\n");
        return 1;
    }

    int thread_count = (int)requested_threads;

    Graph g;
    char error[256];

    if (graph_read(argv[1], &g, error, sizeof(error)) != 0) {
        fprintf(stderr, "Graph error: %s\n", error);
        return 1;
    }

    atomic_int *dist =
        malloc((size_t)g.n * sizeof(atomic_int));

    int *frontier =
        malloc((size_t)g.n * sizeof(int));

    int *next_frontier =
        malloc((size_t)g.n * sizeof(int));

    LocalQueue *queues =
        calloc((size_t)thread_count, sizeof(LocalQueue));

    if (!dist || !frontier || !next_frontier || !queues) {

        fprintf(stderr, "Memory allocation failed\n");

        free(dist);
        free(frontier);
        free(next_frontier);
        free(queues);

        graph_free(&g);

        return 1;
    }

    for (int i = 0; i < g.n; i++)
        atomic_init(&dist[i], -1);

    atomic_store(&dist[g.source], 0);

    frontier[0] = g.source;

    size_t frontier_size = 1;
    int level = 0;

    omp_set_dynamic(0);
    omp_set_num_threads(thread_count);

    double start_time = omp_get_wtime();

    /*
       BFS выполняется по уровням.
       Все потоки обрабатывают текущий frontier.
    */

    while (frontier_size > 0) {

        for (int t = 0; t < thread_count; t++) {
            queues[t].count = 0;
            queues[t].failed = 0;
        }

        size_t next_size = 0;
        int merge_error = 0;

        #pragma omp parallel num_threads(thread_count) \
            shared(frontier, frontier_size, next_frontier, \
                   next_size, queues, dist, g, level, merge_error)
        {
            int tid = omp_get_thread_num();

            /*
               Распределяем текущие вершины между потоками.
            */

            #pragma omp for schedule(dynamic, 64)
            for (int i = 0; i < (int)frontier_size; i++) {

                if (queues[tid].failed)
                    continue;

                int u = frontier[i];

                for (size_t j = g.offset[u];
                     j < g.offset[u + 1]; j++) {

                    int v = g.adj[j];

                    int expected = -1;

                    /*
                       Только один поток может первым
                       назначить расстояние вершине.
                    */

                    if (atomic_compare_exchange_strong_explicit(
                            &dist[v],
                            &expected,
                            level + 1,
                            memory_order_relaxed,
                            memory_order_relaxed)) {

                        if (push_local(&queues[tid], v) != 0) {
                            queues[tid].failed = 1;
                            break;
                        }
                    }
                }
            }

            /*
               Объединение локальных очередей потоков.
            */

            #pragma omp critical
            {
                if (queues[tid].failed ||
                    queues[tid].count >
                    (size_t)g.n - next_size) {

                    merge_error = 1;

                } else {

                    if (queues[tid].count > 0) {

                        memcpy(
                            next_frontier + next_size,
                            queues[tid].data,
                            queues[tid].count * sizeof(int)
                        );

                        next_size += queues[tid].count;
                    }
                }
            }
        }

        if (merge_error) {

            fprintf(stderr,
                    "Error while constructing next frontier\n");

            free(frontier);
            free(next_frontier);
            free(dist);
            free_queues(queues, thread_count);

            graph_free(&g);

            return 1;
        }

        /*
           Переход на следующий уровень BFS.
        */

        int *temp = frontier;
        frontier = next_frontier;
        next_frontier = temp;

        frontier_size = next_size;

        level++;
    }

    double elapsed = omp_get_wtime() - start_time;

    FILE *out = stdout;

    if (argc == 4) {

        out = fopen(argv[3], "w");

        if (!out) {

            perror("Cannot open output file");

            free(frontier);
            free(next_frontier);
            free(dist);
            free_queues(queues, thread_count);

            graph_free(&g);

            return 1;
        }
    }

    for (int i = 0; i < g.n; i++) {
        fprintf(out, "%d %d\n",
                i, atomic_load(&dist[i]));
    }

    if (out != stdout)
        fclose(out);

    fprintf(stderr,
            "openmp_c,%d,%d,%.6f\n",
            g.n, thread_count, elapsed);

    free(frontier);
    free(next_frontier);
    free(dist);
    free_queues(queues, thread_count);

    graph_free(&g);

    return 0;
}
