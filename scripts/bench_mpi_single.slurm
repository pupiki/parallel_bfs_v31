#!/bin/bash
#SBATCH --job-name=bfs-mpi-1node
#SBATCH --partition=cascade
#SBATCH --nodes=1
#SBATCH --ntasks=96
#SBATCH --ntasks-per-node=96
#SBATCH --cpus-per-task=1
#SBATCH --hint=multithread
#SBATCH --time=02:00:00
#SBATCH --mem=64G
#SBATCH --output=logs/mpi-single-%j.out
#SBATCH --error=logs/mpi-single-%j.err

set -euo pipefail

module load compiler/gcc/11
module load mpi/openmpi/4.1.6/gcc/11
module load python/3.12
source "$HOME/venvs/parallel_bfs_v31/bin/activate"

cd "$SLURM_SUBMIT_DIR"

GRAPH="experiments/graphs/random_500k_2m.graph"
REFERENCE="results/hpc_large_smoke/seq.txt"
REPEATS=3
PROCS=(1 2 4 8 16 24 32 48 64 80 96)
NUM_CONFIGS=${#PROCS[@]}

mkdir -p results/benchmarks logs

RAW="results/benchmarks/mpi_single_raw_${SLURM_JOB_ID}.csv"
RUN_LOG="logs/mpi-single-data-${SLURM_JOB_ID}.log"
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

MPI_FLAGS=(
    --mca pml ucx
    --mca btl ^openib
    --use-hwthread-cpus
    --map-by hwthread
    --bind-to hwthread
)

run_and_check() {
    local implementation="$1"
    local processes="$2"
    local repetition="$3"
    local output="/dev/null"

    if [[ "$repetition" -eq 1 ]]; then
        output="$RUN_TMP/${implementation}_${processes}.txt"
    fi

    echo "${implementation}: ${processes} processes, repetition ${repetition}"

    if [[ "$implementation" == "mpi_c" ]]; then
        mpirun -np "$processes" "${MPI_FLAGS[@]}" \
            ./bin/bfs_mpi "$GRAPH" "$output" \
            >/dev/null 2>>"$RUN_LOG"
    else
        mpirun -np "$processes" "${MPI_FLAGS[@]}" \
            python3 python/bfs_mpi.py "$GRAPH" "$output" \
            >/dev/null 2>>"$RUN_LOG"
    fi

    if [[ "$repetition" -eq 1 ]]; then
        if ! cmp -s "$REFERENCE" "$output"; then
            echo "ERROR: Output mismatch: ${implementation}, ${processes} processes" >&2
            exit 1
        fi
        rm -f -- "$output"
        echo "Correctness: PASS (${implementation}, ${processes} processes)"
    fi
}

echo "=================================================="
echo "MPI benchmark: one Cascade node"
echo "Job ID: $SLURM_JOB_ID"
echo "Host: $(hostname)"
echo "Allocated nodes: $SLURM_JOB_NODELIST"
echo "Graph: $GRAPH"
echo "Process counts: ${PROCS[*]}"
echo "Repeats per implementation/process count: $REPEATS"
echo "Date: $(date)"
echo "=================================================="
lscpu

# Sequential baseline, measured on the same compute node.
for repetition in $(seq 1 "$REPEATS"); do
    echo "Sequential baseline, repetition ${repetition}"
    srun --nodes=1 --ntasks=1 --cpus-per-task=1 --cpu-bind=cores \
        ./bin/bfs_seq "$GRAPH" >/dev/null 2>>"$RUN_LOG"
done

for processes in "${PROCS[@]}"; do
    echo "=================================================="
    echo "Testing ${processes} MPI processes"

    for repetition in $(seq 1 "$REPEATS"); do
        run_and_check mpi_c "$processes" "$repetition"
        run_and_check python_mpi "$processes" "$repetition"
    done
done

EXPECTED=$((REPEATS + NUM_CONFIGS * 2 * REPEATS))
ACTUAL=$(grep -Ec '^(seq_c|mpi_c|python_mpi),' "$RUN_LOG" || true)

# The EXIT trap writes the final CSV after this script exits.
echo "Expected measurements: $EXPECTED"
echo "Actual timing records: $ACTUAL"
if [[ "$ACTUAL" -ne "$EXPECTED" ]]; then
    echo "ERROR: Measurement count mismatch" >&2
    exit 1
fi

echo "One-node MPI benchmark completed successfully."
echo "CSV will be saved to: $RAW"
