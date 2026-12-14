#!/bin/bash
#SBATCH --job-name=bfs-threads
#SBATCH --partition=cascade
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=48
#SBATCH --hint=nomultithread
#SBATCH --time=01:00:00
#SBATCH --mem=64G
#SBATCH --output=logs/threads-bench-%j.out
#SBATCH --error=logs/threads-bench-%j.err

set -euo pipefail

module load compiler/gcc/11

cd "$SLURM_SUBMIT_DIR"

GRAPH="experiments/graphs/random_500k_2m.graph"
REPEATS=3
MAX_THREADS=48

mkdir -p results/benchmarks

RAW="results/benchmarks/threads_raw_${SLURM_JOB_ID}.csv"

if [[ ! -f "$GRAPH" ]]; then
    echo "ERROR: Graph not found: $GRAPH" >&2
    exit 1
fi

for binary in bfs_seq bfs_pthreads bfs_openmp; do
    if [[ ! -x "bin/$binary" ]]; then
        echo "ERROR: Binary not found or not executable: bin/$binary" >&2
        exit 1
    fi
done

echo "implementation,n,workers,time_s" > "$RAW"

export OMP_DYNAMIC=FALSE
export OMP_PLACES=cores
export OMP_PROC_BIND=close

echo "======================================"
echo "Pthreads and OpenMP benchmark"
echo "Job ID: $SLURM_JOB_ID"
echo "Host: $(hostname)"
echo "Date: $(date)"
echo "Graph: $GRAPH"
echo "Threads: 1..$MAX_THREADS"
echo "Repeats: $REPEATS"
echo "======================================"

echo "CPU information:"
lscpu

echo "======================================"
echo "Sequential baseline"
echo "======================================"

srun --ntasks=1 --cpus-per-task=1 --cpu-bind=cores \
    bash -c '
        set -euo pipefail
        graph="$1"
        raw="$2"

        for rep in 1 2 3; do
            echo "Sequential repetition $rep"
            ./bin/bfs_seq "$graph" >/dev/null 2>>"$raw"
        done
    ' _ "$GRAPH" "$RAW"

echo "======================================"
echo "Pthreads and OpenMP measurements"
echo "======================================"

for threads in $(seq 1 "$MAX_THREADS"); do
    echo "Testing with $threads threads"

    srun --ntasks=1 --cpus-per-task="$threads" --cpu-bind=cores \
        bash -c '
            set -euo pipefail
            graph="$1"
            raw="$2"
            threads="$3"

            for rep in 1 2 3; do
                echo "Pthreads: $threads threads, repetition $rep"
                ./bin/bfs_pthreads "$graph" "$threads" \
                    >/dev/null 2>>"$raw"

                echo "OpenMP: $threads threads, repetition $rep"
                ./bin/bfs_openmp "$graph" "$threads" \
                    >/dev/null 2>>"$raw"
            done
        ' _ "$GRAPH" "$RAW" "$threads"
done

echo "======================================"
echo "Thread benchmark completed"
echo "======================================"

EXPECTED=$((REPEATS + MAX_THREADS * 2 * REPEATS))
ACTUAL=$(awk 'END { print NR - 1 }' "$RAW")

echo "Raw CSV: $RAW"
echo "Expected measurements: $EXPECTED"
echo "Actual measurements: $ACTUAL"

if [[ "$ACTUAL" -ne "$EXPECTED" ]]; then
    echo "WARNING: Measurement count does not match expected count." >&2
    exit 1
fi

echo "All measurements recorded successfully."
