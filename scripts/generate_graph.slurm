#!/bin/bash
#SBATCH --job-name=bfs-graph-gen
#SBATCH --partition=cascade
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --time=00:30:00
#SBATCH --mem=8G
#SBATCH --output=logs/graph-gen-%j.out
#SBATCH --error=logs/graph-gen-%j.err

set -euo pipefail

module load python/3.12

cd "$SLURM_SUBMIT_DIR"

echo "======================================"
echo "BFS experimental graph generation"
echo "Host: $(hostname)"
echo "Date: $(date)"
echo "======================================"

python3 scripts/generate_experiment_graph.py \
    --vertices 500000 \
    --edges 2000000 \
    --seed 31 \
    --output experiments/graphs/random_500k_2m.graph

echo "======================================"
echo "Graph verification"
echo "======================================"

head -n 1 experiments/graphs/random_500k_2m.graph
wc -l experiments/graphs/random_500k_2m.graph
ls -lh experiments/graphs/random_500k_2m.graph

echo "Graph generation completed."
