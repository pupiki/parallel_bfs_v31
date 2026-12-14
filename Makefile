CC = gcc
MPICC = mpicc

CFLAGS = -O3 -std=c11 -Wall -Wextra -Wpedantic -D_POSIX_C_SOURCE=199309L
PTHREAD_FLAGS = -pthread
OPENMP_FLAGS = -fopenmp

BIN_DIR = bin
COMMON_SRC = src/common/graph.c

.PHONY: all seq pthreads mpi openmp clean

all: seq pthreads mpi openmp

$(BIN_DIR):
	mkdir -p $(BIN_DIR)

seq: $(BIN_DIR)/bfs_seq

pthreads: $(BIN_DIR)/bfs_pthreads

mpi: $(BIN_DIR)/bfs_mpi

openmp: $(BIN_DIR)/bfs_openmp

$(BIN_DIR)/bfs_seq: src/sequential/bfs_seq.c $(COMMON_SRC) src/common/graph.h | $(BIN_DIR)
	$(CC) $(CFLAGS) -Isrc/common $< $(COMMON_SRC) -o $@

$(BIN_DIR)/bfs_pthreads: src/pthreads/bfs_pthreads.c $(COMMON_SRC) src/common/graph.h | $(BIN_DIR)
	$(CC) $(CFLAGS) $(PTHREAD_FLAGS) -Isrc/common $< $(COMMON_SRC) -o $@

$(BIN_DIR)/bfs_mpi: src/mpi/bfs_mpi.c $(COMMON_SRC) src/common/graph.h | $(BIN_DIR)
	$(MPICC) $(CFLAGS) -Isrc/common $< $(COMMON_SRC) -o $@

$(BIN_DIR)/bfs_openmp: src/openmp/bfs_openmp.c $(COMMON_SRC) src/common/graph.h | $(BIN_DIR)
	$(CC) $(CFLAGS) $(OPENMP_FLAGS) -Isrc/common $< $(COMMON_SRC) -o $@

clean:
	rm -rf $(BIN_DIR)
