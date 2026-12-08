#!/bin/bash
#SBATCH --job-name=dh-sweep
#SBATCH --partition=gpu
#SBATCH --time=00:20:00
#SBATCH --array=0-15
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --gpus-per-node=a100:1
#SBATCH --output=logs/%x-%A_%a.out

# One embedding variant per array task: line $SLURM_ARRAY_TASK_ID of jobs/grid.txt.
set -euo pipefail
cd "$SLURM_SUBMIT_DIR"
module -q purge
module load Python/3.11.3-GCCcore-12.3.0
source .venv/bin/activate
export PYTHONUNBUFFERED=1 HF_HOME=/scratch/$USER/.cache/huggingface TOKENIZERS_PARALLELISM=false

nvidia-smi --query-gpu=name --format=csv,noheader
python embed.py --grid jobs/grid.txt --task "$SLURM_ARRAY_TASK_ID" --device cuda
