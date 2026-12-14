
#include "graph.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdint.h>
#include <time.h>

typedef struct {
    const Graph *g;
    const int *frontier;

    size_t begin;
    size_t end;

    int next_level;

    atomic_int *dist;

    int *local;
    size_t count;
    size_t capacity;

    int failed;
} Worker;

/* Добавление найденной вершины в локальный список потока */
static int push_local(Worker *w, int v) {

    if (w->count == w->capacity) {

        size_t new_capacity =
            w->capacity ? w->capacity * 2 : 64;

        if (new_capacity > SIZE_MAX / sizeof(int))
            return -1;

        int *tmp = realloc(
            w->local,
            new_capacity * sizeof(int)
        );

        if (!tmp)
            return -1;

        w->local = tmp;
        w->capacity = new_capacity;
    }

    w->local[w->count++] = v;

    return 0;
}

/* Функция, выполняемая каждым потоком */
static void *worker_function(void *arg) {

    Worker *w = arg;

    for (size_t i = w->begin; i < w->end; i++) {

        int u = w->frontier[i];

        for (size_t j = w->g->offset[u];
             j < w->g->offset[u + 1]; j++) {

            int v = w->g->adj[j];

            int expected = -1;

            if (atomic_compare_exchange_strong_explicit(
                    &w->dist[v],
                    &expected,
                    w->next_level,
                    memory_order_relaxed,
                    memory_order_relaxed)) {

                if (push_local(w, v) != 0) {
                    w->failed = 1;
                    return NULL;
                }
            }
        }
    }

    return NULL;
}

/* Освобождение локальных списков */
static void free_workers(Worker *workers, int count) {

    if (!workers)
        return;

    for (int i = 0; i < count; i++)
        free(workers[i].local);

    free(workers);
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

    pthread_t *threads =
        malloc((size_t)thread_count * sizeof(pthread_t));

    Worker *workers =
        calloc((size_t)thread_count, sizeof(Worker));

    if (!dist || !frontier || !threads || !workers) {

        fprintf(stderr, "Memory allocation failed\n");

        free(dist);
        free(frontier);
        free(threads);
        free(workers);
        graph_free(&g);

        return 1;
    }

    for (int i = 0; i < g.n; i++)
        atomic_init(&dist[i], -1);

    atomic_store(&dist[g.source], 0);

    frontier[0] = g.source;

    size_t frontier_size = 1;
    int level = 0;

    struct timespec start, finish;

    clock_gettime(CLOCK_MONOTONIC, &start);

    while (frontier_size > 0) {

        int active_threads = thread_count;

        if ((size_t)active_threads > frontier_size)
            active_threads = (int)frontier_size;

        int created = 0;
        int thread_error = 0;

        for (int t = 0; t < active_threads; t++) {

            workers[t].g = &g;
            workers[t].frontier = frontier;

            workers[t].begin =
                frontier_size * (size_t)t /
                (size_t)active_threads;

            workers[t].end =
                frontier_size * (size_t)(t + 1) /
                (size_t)active_threads;

            workers[t].next_level = level + 1;
            workers[t].dist = dist;

            workers[t].count = 0;
            workers[t].capacity = 0;
            workers[t].failed = 0;
            workers[t].local = NULL;

            int rc = pthread_create(
                &threads[t],
                NULL,
                worker_function,
                &workers[t]
            );

            if (rc != 0) {
                fprintf(stderr,
                        "pthread_create failed: %d\n", rc);
                thread_error = 1;
                break;
            }

            created++;
        }

        for (int t = 0; t < created; t++) {

            int rc = pthread_join(threads[t], NULL);

            if (rc != 0) {
                fprintf(stderr,
                        "pthread_join failed: %d\n", rc);
                thread_error = 1;
            }
        }

        if (thread_error) {
            free(frontier);
            free(dist);
            free(threads);
            free_workers(workers, thread_count);
            graph_free(&g);
            return 1;
        }

        size_t next_size = 0;

        for (int t = 0; t < active_threads; t++) {

            if (workers[t].failed ||
                workers[t].count > (size_t)g.n - next_size) {

                fprintf(stderr,
                        "Next frontier allocation error\n");

                free(frontier);
                free(dist);
                free(threads);
                free_workers(workers, thread_count);
                graph_free(&g);

                return 1;
            }

            next_size += workers[t].count;
        }

        int *next_frontier = malloc(
            (next_size ? next_size : 1) * sizeof(int)
        );

        if (!next_frontier) {

            fprintf(stderr,
                    "Memory allocation failed\n");

            free(frontier);
            free(dist);
            free(threads);
            free_workers(workers, thread_count);
            graph_free(&g);

            return 1;
        }

        size_t position = 0;

        for (int t = 0; t < active_threads; t++) {

            if (workers[t].count > 0) {

                memcpy(
                    next_frontier + position,
                    workers[t].local,
                    workers[t].count * sizeof(int)
                );

                position += workers[t].count;
            }

            free(workers[t].local);
            workers[t].local = NULL;
        }

        free(frontier);

        frontier = next_frontier;
        frontier_size = next_size;

        level++;
    }

    clock_gettime(CLOCK_MONOTONIC, &finish);

    double elapsed =
        (finish.tv_sec - start.tv_sec) +
        (finish.tv_nsec - start.tv_nsec) / 1e9;

    FILE *out = stdout;

    if (argc == 4) {

        out = fopen(argv[3], "w");

        if (!out) {

            perror("Cannot open output file");

            free(frontier);
            free(dist);
            free(threads);
            free_workers(workers, thread_count);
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
            "pthreads,%d,%d,%.6f\n",
            g.n, thread_count, elapsed);

    free(frontier);
    free(dist);
    free(threads);
    free_workers(workers, thread_count);
    graph_free(&g);

    return 0;
}
