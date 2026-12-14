#include "graph.h"

#include <stdio.h>
#include <stdlib.h>
#include <time.h>

int main(int argc, char **argv) {

    if (argc < 2 || argc > 3) {
        fprintf(stderr,
                "Usage: %s graph_file [output_file]\n",
                argv[0]);
        return 1;
    }

    Graph g;
    char error[256];

    if (graph_read(argv[1], &g, error, sizeof(error)) != 0) {
        fprintf(stderr, "Graph error: %s\n", error);
        return 1;
    }

    int *dist = malloc((size_t)g.n * sizeof(int));
    int *queue = malloc((size_t)g.n * sizeof(int));

    if (!dist || !queue) {
        fprintf(stderr, "Memory allocation failed\n");

        free(dist);
        free(queue);
        graph_free(&g);

        return 1;
    }

    for (int i = 0; i < g.n; i++) {
        dist[i] = -1;
    }

    int front = 0;
    int rear = 0;

    dist[g.source] = 0;
    queue[rear++] = g.source;

    struct timespec start, finish;

    clock_gettime(CLOCK_MONOTONIC, &start);

    while (front < rear) {

        int u = queue[front++];

        for (size_t j = g.offset[u];
             j < g.offset[u + 1]; j++) {

            int v = g.adj[j];

            if (dist[v] == -1) {

                dist[v] = dist[u] + 1;

                queue[rear++] = v;
            }
        }
    }

    clock_gettime(CLOCK_MONOTONIC, &finish);

    double elapsed =
        (finish.tv_sec - start.tv_sec) +
        (finish.tv_nsec - start.tv_nsec) / 1e9;

    FILE *out = stdout;

    if (argc == 3) {
        out = fopen(argv[2], "w");

        if (!out) {
            perror("Cannot open output file");

            free(dist);
            free(queue);
            graph_free(&g);

            return 1;
        }
    }

    for (int i = 0; i < g.n; i++) {
        fprintf(out, "%d %d\n", i, dist[i]);
    }

    if (out != stdout) {
        fclose(out);
    }

    fprintf(stderr,
            "seq_c,%d,1,%.6f\n",
            g.n, elapsed);

    free(dist);
    free(queue);
    graph_free(&g);

    return 0;
}
