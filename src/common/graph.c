#include "graph.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>

static void set_error(char *error, size_t size,
                      const char *message) {
    if (error && size > 0) {
        snprintf(error, size, "%s", message);
    }
}

int graph_read(const char *filename, Graph *g,
               char *error, size_t error_size) {

    memset(g, 0, sizeof(*g));

    FILE *f = fopen(filename, "r");

    if (!f) {
        set_error(error, error_size, "Cannot open graph file");
        return -1;
    }

    int n, m, source;
    char type;

    if (fscanf(f, "%d%d %c%d", &n, &m, &type, &source) != 4) {
        fclose(f);
        set_error(error, error_size, "Invalid graph header");
        return -1;
    }

    if (n <= 0 || m < 0 ||
        source < 0 || source >= n ||
        (type != 'U' && type != 'D')) {
        fclose(f);
        set_error(error, error_size, "Invalid graph parameters");
        return -1;
    }

    int *edge_u = malloc((size_t)(m ? m : 1) * sizeof(int));
    int *edge_v = malloc((size_t)(m ? m : 1) * sizeof(int));

    size_t *degree = calloc((size_t)n, sizeof(size_t));

    if (!edge_u || !edge_v || !degree) {
        fclose(f);
        free(edge_u);
        free(edge_v);
        free(degree);

        set_error(error, error_size, "Memory allocation failed");
        return -1;
    }

    int directed = (type == 'D');

    for (int i = 0; i < m; i++) {

        int u, v;

        if (fscanf(f, "%d%d", &u, &v) != 2 ||
            u < 0 || u >= n ||
            v < 0 || v >= n) {

            fclose(f);
            free(edge_u);
            free(edge_v);
            free(degree);

            set_error(error, error_size, "Invalid edge");
            return -1;
        }

        edge_u[i] = u;
        edge_v[i] = v;

        degree[u]++;

        if (!directed && u != v) {
            degree[v]++;
        }
    }

    fclose(f);

    size_t *offset = malloc(((size_t)n + 1) * sizeof(size_t));

    if (!offset) {
        free(edge_u);
        free(edge_v);
        free(degree);

        set_error(error, error_size, "Memory allocation failed");
        return -1;
    }

    offset[0] = 0;

    for (int i = 0; i < n; i++) {
        if (degree[i] > SIZE_MAX - offset[i]) {
            free(edge_u);
            free(edge_v);
            free(degree);
            free(offset);

            set_error(error, error_size, "Graph is too large");
            return -1;
        }

        offset[i + 1] = offset[i] + degree[i];
    }

    size_t total = offset[n];

    int *adj = malloc((total ? total : 1) * sizeof(int));
    size_t *cursor = malloc((size_t)n * sizeof(size_t));

    if (!adj || !cursor) {
        free(edge_u);
        free(edge_v);
        free(degree);
        free(offset);
        free(adj);
        free(cursor);

        set_error(error, error_size, "Memory allocation failed");
        return -1;
    }

    memcpy(cursor, offset, (size_t)n * sizeof(size_t));

    for (int i = 0; i < m; i++) {

        int u = edge_u[i];
        int v = edge_v[i];

        adj[cursor[u]++] = v;

        if (!directed && u != v) {
            adj[cursor[v]++] = u;
        }
    }

    free(edge_u);
    free(edge_v);
    free(degree);
    free(cursor);

    g->n = n;
    g->m = m;
    g->source = source;
    g->directed = directed;
    g->offset = offset;
    g->adj = adj;

    return 0;
}

void graph_free(Graph *g) {
    free(g->offset);
    free(g->adj);
    memset(g, 0, sizeof(*g));
}
