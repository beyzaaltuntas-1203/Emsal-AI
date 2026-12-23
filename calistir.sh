#!/usr/bin/env bash
# Kullanım:  bash calistir.sh indir   |   bash calistir.sh demo   |   bash calistir.sh app
set -e
cd "$(dirname "$0")"
[ -d .venv ] || { echo "Önce: bash kurulum.sh"; exit 1; }
. .venv/bin/activate
case "$1" in
  indir) python backend/indir.py 2>&1 | tee -a indir_kayit.txt ;;
  demo)  python frontend/demo.py ;;
  app)   python main.py ;;
  *) echo "Kullanım: bash calistir.sh indir | demo | app"; exit 1 ;;
esac
