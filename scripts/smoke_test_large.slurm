#!/bin/bash
#SBATCH --job-name=bfs-large-test
#SBATCH --partition=cascade
#SBATCH --nodes=1
#SBATCH --ntasks=4
#SBATCH --cpus-per-task=4
#SBATCH --time=00:20:00
#SBATCH --mem=16G
#SBATCH --output=logs/large-test-%j.out
#SBATCH --error=logs/large-test-%j.err

set -euo pipefail

module load compiler/gcc/11
module load mpi/openmpi/4.1.6/gcc/11
module load python/3.12

source "$HOME/venvs/parallel_bfs_v31/bin/activate"

cd "$SLURM_SUBMIT_DIR"

mkdir -p results/hpc_large_smoke

GRAPH="experiments/graphs/random_500k_2m.graph"
OUT="results/hpc_large_smoke"

echo "======================================"
echo "Parallel BFS: Large graph test"
echo "Host: $(hostname)"
echo "Date: $(date)"
echo "======================================"

echo "1. Sequential C"
srun --ntasks=1 --cpus-per-task=1 \
    ./bin/bfs_seq "$GRAPH" "$OUT/seq.txt"

echo "2. Pthreads C"
srun --ntasks=1 --cpus-per-task=4 \
    ./bin/bfs_pthreads "$GRAPH" 4 "$OUT/pthreads.txt"

echo "3. OpenMP C"
srun --ntasks=1 --cpus-per-task=4 \
    ./bin/bfs_openmp "$GRAPH" 4 "$OUT/openmp.txt"

echo "4. MPI C"
mpirun -np 4 ./bin/bfs_mpi "$GRAPH" "$OUT/mpi.txt"

echo "5. Python MPI"
mpirun -np 4 python3 python/bfs_mpi.py "$GRAPH" "$OUT/python_mpi.txt"

echo "======================================"
echo "Comparing results"
echo "======================================"

status=0

for impl in pthreads openmp mpi python_mpi
do
    if cmp -s "$OUT/seq.txt" "$OUT/$impl.txt"
    then
        echo "$impl: OK"
    else
        echo "$impl: FAIL"
        status=1
    fi
done

echo "======================================"
echo "Output line counts:"
wc -l "$OUT"/*.txt
echo "======================================"

exit "$status"
