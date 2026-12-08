# Hábrók settings for `hb` (~/GitHub/habrok). Syncs this folder, including the
# git-ignored data/chapters.jsonl, to /scratch/$HB_USER/dh-network.
HB_REMOTE_DIR=/scratch/p309268/dh-network
HB_MODULES="Python/3.11.3-GCCcore-12.3.0"
HB_TIME=00:30:00
HB_CPUS=4
HB_MEM=16G
HB_GPU=a100
HB_EXCLUDES="/network.json /index.html /src/ /vendor/ /node_modules/ /dist/ /package*.json /vite.config.js"
