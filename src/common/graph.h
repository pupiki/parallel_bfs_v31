#ifndef GRAPH_H
#define GRAPH_H

#include <stddef.h>

typedef struct {
    int n;
    int m;
    int source;
    int directed;

    size_t *offset;
    int *adj;
} Graph;

int graph_read(const char *filename, Graph *g,
               char *error, size_t error_size);

void graph_free(Graph *g);

#endif
