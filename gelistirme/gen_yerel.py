"""Colab defterlerinden YEREL (Linux bilgisayar) betiklerini üretir; mantık aynı kalır, yalnızca ortam kısımları değişir.
Kullanım (depo kökünden): python3 gelistirme/gen_yerel.py gelistirme/defterler/lexagent_demo_v5.ipynb gelistirme/defterler/lexagent_veri_indir_v1.ipynb .
Çıktı klasörü depo kökü (.) olursa demo.py, indir.py, kurulum.sh, calistir.sh, BENIOKU.md yerinde güncellenir."""
import json, sys, os, shutil, re
DEMO, INDIR, OUT = sys.argv[1:4]
D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # depo kökü: modüllerin TEK kaynağı
os.makedirs(OUT, exist_ok=True)

def hucreler(p):
    return ["".join(c["source"]) for c in json.load(open(p))["cells"]]

def bul(h, isaret):
    """Demo defterinde içeriğe göre TEK hücre bulur (hücre sırası değişse de zincir bozulmaz)."""
    x = [c for c in h if isaret in c and not c.startswith("%%writefile")]
    assert len(x) == 1, f"'{isaret}' için {len(x)} hücre bulundu"
    return x[0]

def degistir(s, eski, yeni):
    assert eski in s, f"bulunamadı: {eski[:60]}"
    return s.replace(eski, yeni)

ORTAK_BAS = '''#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""{baslik}
Bu dosya Colab defteriyle AYNI mantığı çalıştırır (otomatik üretildi); yalnızca dosya yolları yereldir."""
import os, sys, time, json, hashlib, importlib, shutil
KOD_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKEND_DIR = os.path.join(KOD_DIR, "backend")
for _d in (KOD_DIR, BACKEND_DIR):
    if _d not in sys.path:
        sys.path.insert(0, _d)
os.chdir(KOD_DIR)
DRIVE_DIR = os.environ.get("LEXAGENT_VERI", os.path.join(KOD_DIR, "veri"))   # Colab'daki Drive klasörünün karşılığı
os.makedirs(DRIVE_DIR, exist_ok=True)
'''

# ------------------------------------------------------------------ indir.py
h = hucreler(INDIR)
ayar = degistir(h[1], 'DRIVE_DIR = "/content/drive/MyDrive/lexagent"\n', "")
ayar = degistir(ayar, 'GECICI = "/content/hf_gecici"               # Colab yerel diski (geçici)',
                'GECICI = os.path.join(DRIVE_DIR, "_gecici")   # indirme sırasında geçici klasör')
import_hucre = degistir(h[5], '''for f in ("lexagent_core.py", "lexagent_mevzuat.py"):
    shutil.copy(f, f"{DRIVE_DIR}/{f}")''', "")
liste = degistir(h[6], 'shutil.disk_usage("/content").free', 'shutil.disk_usage(DRIVE_DIR).free')
liste = degistir(liste, "Colab yerel boş", "(geçici için aynı disk)")
liste = degistir(liste, "Drive boş:", "Disk boş:")
liste = degistir(liste, "⛔ Drive'da yer yetmiyor", "⛔ Diskte yer yetmiyor")
liste = degistir(liste, "Drive'da yer aç", "Diskte yer aç")
# Veri sürümü SABİT: proje arkadaşları aynı veriyi indirsin (2026-11-30'da indirilen sürüm). LEXAGENT_HF_SURUM=en_guncel ile güncel sürüm alınır.
liste = degistir(liste, "REV = api.dataset_info(REPO).sha", '''REV_SABIT = "e9062174adcdee8386b94cebd01df7264268e86b"   # projenin kullandığı sürüm
REV = os.environ.get("LEXAGENT_HF_SURUM", REV_SABIT)
if REV == "en_guncel":
    REV = api.dataset_info(REPO).sha
try:
    api.dataset_info(REPO, revision=REV)
except Exception as e:
    print(f"⚠ Sabit veri sürümü ({REV[:10]}) kaynakta bulunamadı; en güncel sürüm indirilecek ({type(e).__name__}).")
    REV = api.dataset_info(REPO).sha''')
mevzuat_hucre = degistir(h[8], "MEV_REV = HfApi().dataset_info(MEVZUAT_REPO).sha", '''MEV_REV_SABIT = "ea8d51f82047a25ffc547ae1aaaa08b077d70a9d"   # projenin kullandığı mevzuat sürümü
MEV_REV = os.environ.get("LEXAGENT_HF_MEVZUAT_SURUM", MEV_REV_SABIT)
if MEV_REV == "en_guncel":
    MEV_REV = HfApi().dataset_info(MEVZUAT_REPO).sha
try:
    HfApi().dataset_info(MEVZUAT_REPO, revision=MEV_REV)
except Exception as e:
    print(f"⚠ Sabit mevzuat sürümü ({MEV_REV[:10]}) bulunamadı; en güncel sürüm indirilecek ({type(e).__name__}).")
    MEV_REV = HfApi().dataset_info(MEVZUAT_REPO).sha''')
# yerelde Drive ve geçici klasör aynı diskte: dosya kopyalamak yerine taşı (yer ve zaman tasarrufu)
indir = degistir(h[7], 'shutil.copyfile(yerel, hedef + ".part"); os.replace(hedef + ".part", hedef)', 'os.replace(yerel, hedef)')
indir = degistir(indir, "            os.remove(yerel)\n", "")
rapor = degistir(h[10], '''drive.flush_and_unmount()      # bekleyen tüm yazmaları Drive'a gönderir
print("Drive'a yazma tamamlandı. (Drive bağlantısı kapatıldı; başka defterde yeniden bağlanır.)")''',
                 'print(f"Rapor kaydedildi: {DRIVE_DIR}/veri_raporu_v1.json")')
for x in (ayar, import_hucre, liste, indir, mevzuat_hucre, h[9], rapor):
    assert "google.colab" not in x and "/content" not in x, x[:200]
govde = "\n\n".join([ORTAK_BAS.format(baslik="EmsalAI - veri seti ve mevzuat indirme (yerel)"),
                     ayar, "for d in (DRIVE_DIR, HEDEF, MEVZUAT_DIR, GECICI):\n    os.makedirs(d, exist_ok=True)",
                     import_hucre, liste, indir, mevzuat_hucre, h[9], rapor])
os.makedirs(f"{OUT}/backend", exist_ok=True)
os.makedirs(f"{OUT}/frontend", exist_ok=True)
open(f"{OUT}/backend/indir.py", "w").write(govde)

# ------------------------------------------------------------------ demo.py
h = hucreler(DEMO)
ayar = degistir(bul(h, "AYARLAR (yalnızca bu hücreyi düzenle)"), 'DRIVE_DIR = "/content/drive/MyDrive/lexagent"\n', "")
ayar = degistir(ayar, 'MINI_N = 3000          # Drive\'da veri yoksa Hugging Face\'ten çekilecek karar sayısı',
                'MINI_N = 3000          # yerel Yargıtay dosyası da yoksa Hugging Face\'ten çekilecek karar sayısı\n'
                'YEREL_N = int(os.environ.get("LEXAGENT_N", 20000))   # yerel Yargıtay dosyalarından indekslenecek karar sayısı')
ayar = degistir(ayar, 'PAYLAS = True          # True: herkese açık geçici bağlantı (72 saat). False: yalnızca not defteri içinde',
                'PAYLAS = os.environ.get("LEXAGENT_PAYLAS", "0") == "1"   # varsayılan: yalnızca bu bilgisayarda (http://127.0.0.1:7860)')
anahtar = '''API_ANAHTARI = os.environ.get("ANTHROPIC_API_KEY")   # isteğe bağlı; arayüzden de girilebilir
print("LLM anahtarı:", "var" if API_ANAHTARI else "yok (taslaklar kural tabanlı üretilir)")'''
import_hucre = degistir(bul(h, "lx.selftest(); mz.selftest(); ag.selftest(); am.selftest()"), '''import shutil
for f in ("lexagent_core.py", "lexagent_agents.py", "lexagent_mevzuat.py", "lexagent_aym.py"):
    shutil.copy(f, f"{DRIVE_DIR}/{f}")''', "")
YEREL_VERI = '''
def yerel_veri_olustur(n=YEREL_N, seed=42):
    """indir.py ile inmiş YEREL Yargıtay dosyalarından, tüm dosyalara yayılmış n kararlık örneklem.
    Bellek için: satır grubu satır grubu okunur, yalnızca gereken sütunlar alınır."""
    import random
    rnd = random.Random(seed)
    dosyalar = sorted(os.path.join(r, f) for r, _, fs in os.walk(os.path.join(DRIVE_DIR, "hf_veri", "data", "yargitay"))
                      for f in fs if f.endswith(".parquet"))
    kol = ["id", "court", "esas_no", "karar_no", "karar_tarihi", "year", "text"]
    kota = n // max(1, len(dosyalar)) + 1
    parcalar = []
    for p in dosyalar:
        pf = pq.ParquetFile(p)
        gruplar = list(range(pf.num_row_groups)); rnd.shuffle(gruplar)
        al = 0
        for g in gruplar[:3]:
            x = pf.read_row_group(g, columns=kol).to_pandas()
            x = x[x["text"].astype(str).str.len() >= 300]
            x = x.sample(min(len(x), kota - al), random_state=seed)
            parcalar.append(x); al += len(x)
            if al >= kota: break
        print(f"  {os.path.basename(p)}: {al}")
    ham = pd.concat(parcalar, ignore_index=True).drop_duplicates(subset=["court", "esas_no", "karar_no"])
    ham = ham.sample(min(n, len(ham)), random_state=seed)
    ham["text"] = ham["text"].map(lambda t: s_(t) if len(s_(t)) <= 60000 else s_(t)[:30000] + "\\n" + s_(t)[-30000:])
    return isle(ham.reset_index(drop=True))

YEREL_VAR = os.path.isdir(os.path.join(DRIVE_DIR, "hf_veri", "data", "yargitay"))
# Hazır veri paketiyle (veri_kur.sh) gelen indeks, ham Yargıtay dosyaları OLMADAN da kullanılır.
HAZIR_INDEKS = os.path.exists(os.path.join(DRIVE_DIR, "pilot_islenmis_yerel.parquet"))
'''
veri = degistir(bul(h, "VERI_YOLU = None"), "VERI_YOLU = None\nfor m in VERI_TERCIH:", YEREL_VERI + "VERI_YOLU = None\nfor m in ([\"yerel\"] if (YEREL_VAR or HAZIR_INDEKS) else []) + VERI_TERCIH:")
veri = degistir(veri, '''    print("Drive'da işlenmiş veri yok; mini örneklem oluşturuluyor (birkaç dakika).")
    t0 = time.time()
    df = mini_veri_olustur()
    VERI_YOLU = f"{DRIVE_DIR}/pilot_islenmis_demo_mini.parquet"''', '''    t0 = time.time()
    if YEREL_VAR:
        print(f"İlk açılış: yerel Yargıtay dosyalarından {YEREL_N} kararlık indeks hazırlanıyor (bir kez).")
        df = yerel_veri_olustur(); VERI_YOLU = f"{DRIVE_DIR}/pilot_islenmis_yerel.parquet"
    else:
        print("Yerel veri yok (önce indir.py); Hugging Face'ten mini örneklem oluşturuluyor.")
        df = mini_veri_olustur(); VERI_YOLU = f"{DRIVE_DIR}/pilot_islenmis_demo_mini.parquet"''')
veri = degistir(veri, 'print(f"Mini veri hazır ve Drive\'a kaydedildi ({time.time()-t0:.0f} sn).")',
                'print(f"Veri hazır ve kaydedildi: {VERI_YOLU} ({time.time()-t0:.0f} sn).")')
veri = degistir(veri, 'print("Drive\'dan yüklendi:", VERI_YOLU)', 'print("Kayıtlı veriden yüklendi:", VERI_YOLU)')
emb = degistir(bul(h, "ADAYLAR = ["), "Gömmeler üretildi ve Drive'a kaydedildi", "Gömmeler üretildi ve kaydedildi")
emb = degistir(emb, '''    if onbellekli:''', '''    if not onbellekli and not GPU:
        print(f"Gömme üretimi işlemcide yapılacak: {len(df)} karar için kabaca {len(df)/15/60:.0f}–{len(df)/8/60:.0f} dk (yalnızca ilk açılışta).")
    if onbellekli:''')
mev_hucre = bul(h, "def _mevzuat_tablosu():")
mev_hucre = degistir(mev_hucre, "Açmak için önce veri indirme defterini çalıştırın.", "Açmak için önce: bash calistir.sh indir")
aym_hucre = bul(h, "AYM_YOLU = f\"{DRIVE_DIR}/aym_islenmis_v1.parquet\"")
anlam_hucre = bul(h, "ANLAM_MODEL, ANLAM_UZUNLUK =")
ui = bul(h, "with gr.Blocks(")
calistir = '''
if __name__ == "__main__":
    _port = int(os.environ.get("LEXAGENT_PORT", 7860))
    print(f"Tarayıcıda açılıyor: http://127.0.0.1:{_port}  (durdurmak için bu pencerede Ctrl+C)")
    demo.launch(share=PAYLAS, inbrowser=True, server_name="127.0.0.1", server_port=_port)
'''
for x in (ayar, import_hucre, veri, emb, mev_hucre, aym_hucre, anlam_hucre, ui):
    assert "google.colab" not in x and "/content" not in x, x[:200]
govde = "\n\n".join([ORTAK_BAS.format(baslik="EmsalAI - taslak site (yerel)"), "import pyarrow.parquet as pq, pandas as pd",
                     ayar, anahtar, import_hucre, veri, emb, mev_hucre, aym_hucre, anlam_hucre, ui, calistir])
open(f"{OUT}/frontend/demo.py", "w").write(govde)

for f in ("lexagent_core.py", "lexagent_agents.py", "lexagent_mevzuat.py", "lexagent_aym.py", "gommeler_uret_v1.py"):
    if os.path.abspath(f"{D}/backend/{f}") != os.path.abspath(f"{OUT}/backend/{f}"):      # çıktı depo köküyse kopyalamaya gerek yok
        shutil.copy(f"{D}/backend/{f}", f"{OUT}/backend/{f}")

open(f"{OUT}/kurulum.sh", "w").write(r'''#!/usr/bin/env bash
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
''')
open(f"{OUT}/calistir.sh", "w").write(r'''#!/usr/bin/env bash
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
''')
open(f"{OUT}/BENIOKU.md", "w").write('''# EmsalAI — yerel kurulum (v6)

Her şey bu klasörün içinde kalır: kod, Python ortamı (`.venv`) ve veri (`veri/`). Sisteme bir şey kurmaz.

## 1. Kurulum (bir kez, ~5 dk)
    bash kurulum.sh
Sonunda `KURULUM TAMAM` yazmalı.

## 2. Veriyi indir (bir kez, ~6 GB, 15–40 dk)
    bash calistir.sh indir
Kesilirse aynı komutu yeniden çalıştır; inen dosyalar atlanır. Sondaki `=== RAPOR ===` bölümünü gönder.
Çıktı ayrıca `indir_kayit.txt` dosyasına yazılır.

## 3. Demo
    bash calistir.sh demo
Tarayıcıda http://127.0.0.1:7860 açılır. Mevzuat sekmesi ve madde doğrulama, `veri/mevzuat/mevzuat_maddeler_v1.parquet`
varsa açılır (2. adım bunu üretir); yoksa demo bunlar kapalı olarak çalışır. v3'te demo madde tablosunu ham kanun metninden
(`veri/mevzuat/kanunlar_v1.parquet`) güncel bölücüyle kendisi üretir (`mevzuat_maddeler_v2.parquet`, ilk açılışta ≈5 sn).
AYM bireysel başvuru sekmesi `veri/hf_veri/data/aym_bb` varsa açılır; kararlar ilk açılışta bir kez işlenir (≈1–3 dk).

## Anlamsal mevzuat araması (v4)
`veri/mevzuat_emb_<anahtar>.npy` dosyası varsa mevzuat araması anlam benzerliğiyle yapılır; yoksa anahtar sözcükle (BM25).
Dosya adındaki anahtar, madde tablosuyla birebir eşleşmezse dosya KULLANILMAZ ve demo açılışta bunu yazar. O durumda dosyayı yeniden üret
(işlemcide ≈10–20 dk, bilgisayar o sırada yavaşlar):

    .venv/bin/python backend/gommeler_uret_v1.py veri mevzuat İlk açılışta indeks ve gömmeler hazırlanır (işlemcide 20 bin karar için
yaklaşık 20–45 dk; bilgisayar o sırada yavaşlar). Sonraki açılışlar birkaç saniyedir.

## Ayarlar (komutun önüne yazılır)
- `LEXAGENT_N=10000 bash calistir.sh demo` → daha küçük indeks (daha hızlı ilk açılış)
- `LEXAGENT_PAYLAS=1 bash calistir.sh demo` → herkese açık geçici bağlantı (gerçek müvekkil verisi girme)
- `ANTHROPIC_API_KEY=... bash calistir.sh demo` → taslaklarda isteğe bağlı LLM dil iyileştirmesi

## Bellek notu
Bu bilgisayarda ~6,6 GB RAM var. İndeks hazırlanırken tarayıcı sekmelerini ve büyük uygulamaları kapat.
''')
print("üretildi:", sorted(os.listdir(OUT)))
