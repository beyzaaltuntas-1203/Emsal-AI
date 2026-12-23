#!/usr/bin/env bash
# EmsalAI yerel kurulum: ayrı bir Python ortamı (.venv) kurar. Sistemi değiştirmez. Yeniden çalıştırılabilir.
set -e
cd "$(dirname "$0")"
PY=${PYTHON:-python3}
echo "Python: $($PY --version)"
if [ ! -d .venv ]; then
  $PY -m venv .venv || { echo "⛔ venv kurulamadı. Ubuntu/Debian'da: sudo apt install python3-venv  (sonra yeniden: bash kurulum.sh)"; exit 1; }
fi
. .venv/bin/activate
python -m pip install -q --upgrade pip
# Yalnızca İŞLEMCİ (CPU) sürümü torch: NVIDIA kartı yok; CUDA sürümü ~2,5 GB yer kaplardı, bu ~200 MB.
python -m pip install -q "gradio>=4.44" pandas numpy pyarrow "huggingface_hub" datasets python-docx pypdf anthropic
if python -m pip install -q torch --index-url https://download.pytorch.org/whl/cpu; then
  python -m pip install -q "sentence-transformers"
else
  # PyPI'deki torch Linux'ta NVIDIA kütüphaneleriyle ~2,5 GB+ iner: diski doldurmamak için BİLEREK kurulmaz.
  echo "⚠ PyTorch (CPU) kurulamadı (download.pytorch.org erişilemedi). Anlamsal arama kapalı; demo yedek (sözcüksel) aramayla çalışır."
  echo "  İnternet bağlantısı düzelince 'bash kurulum.sh' komutunu yeniden çalıştır."
fi
PYTHONPATH=backend python - <<'EOF'
import importlib
for m in ["gradio", "pandas", "pyarrow", "huggingface_hub", "datasets", "docx", "pypdf"]:
    importlib.import_module(m)
try:
    importlib.import_module("sentence_transformers"); print("Anlamsal arama: AÇIK")
except Exception:
    print("Anlamsal arama: KAPALI (yedek arama)")
import lexagent_core as lx, lexagent_agents as ag, lexagent_mevzuat as mz, lexagent_aym as am
lx.selftest(); ag.selftest(); mz.selftest(); am.selftest()
print("KURULUM TAMAM")
EOF
