#!/bin/bash
#SBATCH --job-name=bfs-mpi-112
#SBATCH --partition=cascade
#SBATCH --nodes=2
#SBATCH --ntasks=112
#SBATCH --ntasks-per-node=56
#SBATCH --cpus-per-task=1
#SBATCH --hint=multithread
#SBATCH --time=00:30:00
#SBATCH --mem=64G
#SBATCH --output=logs/mpi-112-%j.out
#SBATCH --error=logs/mpi-112-%j.err

set -euo pipefail

module load compiler/gcc/11
module load mpi/openmpi/4.1.6/gcc/11
module load python/3.12
source "$HOME/venvs/parallel_bfs_v31/bin/activate"

cd "$SLURM_SUBMIT_DIR"

GRAPH="experiments/graphs/random_500k_2m.graph"
REFERENCE="results/hpc_large_smoke/seq.txt"
REPEATS=3
PROCESSES=112

mkdir -p results/benchmarks logs

RAW="results/benchmarks/mpi_112_raw_${SLURM_JOB_ID}.csv"
RUN_LOG="logs/mpi-112-data-${SLURM_JOB_ID}.log"
RUN_TMP="results/benchmarks/mpi_tmp_${SLURM_JOB_ID}"

if [[ ! -s "$GRAPH" ]]; then
    echo "ERROR: Graph not found or empty: $GRAPH" >&2
    exit 1
fi
if [[ ! -s "$REFERENCE" ]]; then
    echo "ERROR: Reference output not found or empty: $REFERENCE" >&2
    exit 1
fi
for binary in bin/bfs_seq bin/bfs_mpi; do
    if [[ ! -x "$binary" ]]; then
        echo "ERROR: Binary missing or not executable: $binary" >&2
        exit 1
    fi
done
if [[ ! -f python/bfs_mpi.py ]]; then
    echo "ERROR: Python MPI program not found" >&2
    exit 1
fi

mkdir -p "$RUN_TMP"
printf 'implementation,n,workers,time_s\n' > "$RAW"
: > "$RUN_LOG"

cleanup() {
    local tmp_csv="${RAW}.tmp"
    {
        printf 'implementation,n,workers,time_s\n'
        grep -E '^(seq_c|mpi_c|python_mpi),' "$RUN_LOG" || true
    } > "$tmp_csv"
    mv "$tmp_csv" "$RAW"
    rm -rf -- "$RUN_TMP"
}
trap cleanup EXIT

export OMP_NUM_THREADS=1

MPI_COMMON=(
    --mca pml ucx
    --mca btl ^openib
    --use-hwthread-cpus
    --bind-to hwthread
)

run_and_check() {
    local implementation="$1"
    local repetition="$2"
    local output="/dev/null"

    if [[ "$repetition" -eq 1 ]]; then
        output="$RUN_TMP/${implementation}_${PROCESSES}.txt"
    fi

    echo "${implementation}: ${PROCESSES} processes, repetition ${repetition}"

    if [[ "$implementation" == "mpi_c" ]]; then
        mpirun -np "$PROCESSES" "${MPI_COMMON[@]}" \
            --map-by ppr:56:node \
            ./bin/bfs_mpi "$GRAPH" "$output" \
            >/dev/null 2>>"$RUN_LOG"
    else
        mpirun -np "$PROCESSES" "${MPI_COMMON[@]}" \
            --map-by ppr:56:node \
            python3 python/bfs_mpi.py "$GRAPH" "$output" \
            >/dev/null 2>>"$RUN_LOG"
    fi

    if [[ "$repetition" -eq 1 ]]; then
        if ! cmp -s "$REFERENCE" "$output"; then
            echo "ERROR: Output mismatch: ${implementation}, ${PROCESSES} processes" >&2
            exit 1
        fi
        rm -f -- "$output"
        echo "Correctness: PASS (${implementation}, ${PROCESSES} processes)"
    fi
}

echo "=================================================="
echo "MPI benchmark: 112 processes across two Cascade nodes"
echo "Job ID: $SLURM_JOB_ID"
echo "Allocated nodes: $SLURM_JOB_NODELIST"
echo "Processes: $PROCESSES (56 per node)"
echo "Graph: $GRAPH"
echo "Repeats per implementation: $REPEATS"
echo "Date: $(date)"
echo "=================================================="
lscpu

for repetition in $(seq 1 "$REPEATS"); do
    echo "Sequential baseline, repetition ${repetition}"
    srun --nodes=1 --ntasks=1 --cpus-per-task=1 --cpu-bind=cores \
        ./bin/bfs_seq "$GRAPH" >/dev/null 2>>"$RUN_LOG"
done

for repetition in $(seq 1 "$REPEATS"); do
    run_and_check mpi_c "$repetition"
    run_and_check python_mpi "$repetition"
done

EXPECTED=$((REPEATS * 3))
ACTUAL=$(grep -Ec '^(seq_c|mpi_c|python_mpi),' "$RUN_LOG" || true)

echo "Expected measurements: $EXPECTED"
echo "Actual timing records: $ACTUAL"
if [[ "$ACTUAL" -ne "$EXPECTED" ]]; then
    echo "ERROR: Measurement count mismatch" >&2
    exit 1
fi

echo "112-process MPI benchmark completed successfully."
echo "CSV: $RAW"
echo "Timing log: $RUN_LOG"
