#!/usr/bin/env bash
#SBATCH --job-name=galois-triangles
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=16
#SBATCH --time=00:20:00

set -euo pipefail
cd "${SLURM_SUBMIT_DIR:?Submit from the GraphL2 directory}"

max_threads="${SLURM_CPUS_PER_TASK:?Set --cpus-per-task}"
threads=(1)
for ((count = 2; count < max_threads; count *= 2)); do
    threads+=("$count")
done
if ((max_threads > 1)); then
    threads+=("$max_threads")
fi

hostname
lscpu
# Keep the CPU mask assigned by Slurm when Galois starts its thread pool.
export GALOIS_DO_NOT_BIND_THREADS=1
srun --ntasks=1 --cpus-per-task="$max_threads" --cpu-bind=cores \
    python3 scripts/run_benchmark.py --graphs graphs/suitesparse graphs/synthetic \
    --algorithms orderedCount nodeiterator edgeiterator --threads "${threads[@]}" \
    --runs 5 --output "results/slurm-${SLURM_JOB_ID}"
