#!/bin/bash
#SBATCH --job-name=dh-embed
#SBATCH --partition=gpu
#SBATCH --time=00:30:00
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --gpus-per-node=a100:1
#SBATCH --output=logs/%x-%j.out

set -euo pipefail
cd "$SLURM_SUBMIT_DIR"
module -q purge
module load Python/3.11.3-GCCcore-12.3.0
source .venv/bin/activate
export PYTHONUNBUFFERED=1 HF_HOME=/scratch/$USER/.cache/huggingface

nvidia-smi --query-gpu=name,memory.total --format=csv
python -c "import torch; print(torch.__version__, torch.cuda.get_device_name(0), torch.cuda.get_arch_list())"
python embed.py --model Alibaba-NLP/gte-base-en-v1.5 --chunk 512 --device cuda
