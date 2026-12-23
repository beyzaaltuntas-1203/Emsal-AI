import json, sys, os
D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # depo kökü: modüllerin TEK kaynağı
core = open(f"{D}/backend/lexagent_core.py").read().rstrip() + "\n"
mevz = open(f"{D}/backend/lexagent_mevzuat.py").read().rstrip() + "\n"
CIKTI = sys.argv[1]

def L(t): return t.strip("\n").splitlines(True)
cells = []
def md(t): cells.append({"cell_type": "markdown", "metadata": {}, "source": L(t)})
def code(t): cells.append({"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": L(t)})

md("""
# LexAgent — Veri İndirme ve Mevzuat Hazırlama (v1)
Bu defter **bir kez** çalıştırılır. Yaptıkları:
1. `mrfg/turkish-court-decisions` setinin **tamamını** (≈5,5 GB, 30 dosya: Yargıtay, UYAP emsal, Danıştay, AYM bireysel başvuru, AYM norm denetimi) Drive'a indirir. Her dosyanın boyutu ve SHA-256 özeti Hugging Face'teki kayıtla karşılaştırılır, okunabilirliği sınanır.
2. Yürürlükteki kanunları (Anayasa dahil, `hasankursun/turkish-legislation-corpus`, mevzuat.gov.tr kaynaklı, CC-BY-4.0) indirir ve **madde madde** tabloya çevirir.
3. AYM ve Danıştay kararlarının yapısını tarar (sonraki adımda olay anlatımlı arama ve sonuç çıkarıcı için).

**Nasıl çalıştırılır:** Çalışma zamanı → **Tümünü çalıştır**. GPU gerekmez. Süre: yaklaşık 15–40 dakika (Drive hızına bağlı).
**Yarıda kalırsa:** aynı defteri yeniden çalıştır. Tamamlanmış dosyalar atlanır, kalanlardan devam edilir.
**Drive'da en az ~6,5 GB boş yer gerekir.** Yer yoksa AYARLAR'da `KLASORLER` ile bir kısmını seç.
En sondaki `=== RAPOR ===` bölümünü kopyalayıp bana gönder.
""")

code('''
# ===================== AYARLAR =====================
DRIVE_DIR = "/content/drive/MyDrive/lexagent"
REPO = "mrfg/turkish-court-decisions"
KLASORLER = None        # None = hepsi. Örn. ["emsal", "aym_bb", "aym_norm", "danistay"] (yer azsa Yargıtay'ı sonra indir)
MEVZUAT_REPO = "hasankursun/turkish-legislation-corpus"
HEDEF = f"{DRIVE_DIR}/hf_veri"              # pilot hattı da Yargıtay dosyalarını buradan okur
MEVZUAT_DIR = f"{DRIVE_DIR}/mevzuat"
GECICI = "/content/hf_gecici"               # Colab yerel diski (geçici)
YER_KONTROLU = True     # Drive'da yer olduğundan eminsen ve kontrol yanlış uyarı veriyorsa False yap
RAPOR = {}
''')

code('''
import subprocess, sys, os, time, json, hashlib, shutil, importlib
subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", "-U", "huggingface_hub", "datasets", "pyarrow"])
from google.colab import drive
drive.mount("/content/drive")
for d in (DRIVE_DIR, HEDEF, MEVZUAT_DIR, GECICI):
    os.makedirs(d, exist_ok=True)
print("Kurulum tamam.")
''')

cells.append({"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": L("%%writefile lexagent_core.py\n" + core)})
cells.append({"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": L("%%writefile lexagent_mevzuat.py\n" + mevz)})

code('''
import lexagent_core as lx, lexagent_mevzuat as mz
importlib.reload(lx); importlib.reload(mz)
lx.selftest(); mz.selftest()
for f in ("lexagent_core.py", "lexagent_mevzuat.py"):
    shutil.copy(f, f"{DRIVE_DIR}/{f}")
''')

code('''
# ---- 1) Dosya listesi, sürüm sabitleme, yer kontrolü
from huggingface_hub import HfApi, hf_hub_download
api = HfApi()
REV = api.dataset_info(REPO).sha                 # bu sürüm sabitlenir: tüm dosyalar aynı sürümden gelir
DOSYALAR = []
for o in api.list_repo_tree(REPO, repo_type="dataset", path_in_repo="data", recursive=True, revision=REV):
    yol = getattr(o, "path", "")
    if not yol.endswith(".parquet"):
        continue
    klasor = yol.split("/")[1]
    if KLASORLER and klasor not in KLASORLER:
        continue
    lfs = getattr(o, "lfs", None)
    sha = getattr(lfs, "sha256", None) if lfs is not None and not isinstance(lfs, dict) else (lfs or {}).get("sha256")
    DOSYALAR.append({"yol": yol, "klasor": klasor, "boyut": int(getattr(o, "size", 0) or 0), "sha256": sha})
assert DOSYALAR, "Dosya listesi boş geldi (KLASORLER ayarını kontrol et)."

def hedef_yolu(d): return os.path.join(HEDEF, d["yol"])
def tamam_mi(d):
    p = hedef_yolu(d)
    return os.path.exists(p) and os.path.getsize(p) == d["boyut"]

kalan = [d for d in DOSYALAR if not tamam_mi(d)]
gerekli = sum(d["boyut"] for d in kalan)
bos_drive = shutil.disk_usage(DRIVE_DIR).free
bos_yerel = shutil.disk_usage("/content").free
GB = 1024 ** 3
print(f"Sürüm: {REV[:10]} | dosya: {len(DOSYALAR)} | toplam: {sum(d['boyut'] for d in DOSYALAR)/GB:.2f} GB")
ozet = {}
for d in DOSYALAR:
    o = ozet.setdefault(d["klasor"], [0, 0]); o[0] += 1; o[1] += d["boyut"]
for k, (n, b) in sorted(ozet.items()):
    print(f"  {k:12s} {n:3d} dosya  {b/GB:6.2f} GB")
print(f"İndirilecek: {len(kalan)} dosya, {gerekli/GB:.2f} GB | Drive boş: {bos_drive/GB:.1f} GB | Colab yerel boş: {bos_yerel/GB:.1f} GB")
if YER_KONTROLU and gerekli > bos_drive * 0.97:
    raise SystemExit(f"⛔ Drive'da yer yetmiyor ({gerekli/GB:.1f} GB gerekli, {bos_drive/GB:.1f} GB boş). "
                     "Drive'da yer aç veya AYARLAR'da KLASORLER ile bir kısmını seç, sonra yeniden çalıştır. (Yer olduğundan eminsen YER_KONTROLU = False.)")
RAPOR.update(surum=REV[:10], dosya_sayisi=len(DOSYALAR), toplam_gb=round(sum(d["boyut"] for d in DOSYALAR) / GB, 2),
             klasorler={k: n for k, (n, b) in ozet.items()})
''')

code('''
# ---- 2) İndir → doğrula (boyut + SHA-256 + parquet okunabilir) → Drive'a kopyala. Yeniden çalıştırılabilir.
import pyarrow.parquet as pq

def sha256_dosya(p, blok=8 * 1024 * 1024):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while True:
            b = f.read(blok)
            if not b: break
            h.update(b)
    return h.hexdigest()

MANIFEST_YOL = f"{HEDEF}/manifest_v1.json"
MANIFEST = json.load(open(MANIFEST_YOL)) if os.path.exists(MANIFEST_YOL) else {}
HATALI = []
t_bas = time.time()
for j, d in enumerate(DOSYALAR, start=1):
    etiket = f"[{j}/{len(DOSYALAR)}] {d['yol']} ({d['boyut']/GB:.2f} GB)"
    if tamam_mi(d) and MANIFEST.get(d["yol"], {}).get("dogrulandi"):
        print(etiket, "→ zaten var, atlandı"); continue
    for deneme in range(3):
        try:
            t0 = time.time()
            yerel = hf_hub_download(REPO, d["yol"], repo_type="dataset", revision=REV, local_dir=GECICI)
            assert os.path.getsize(yerel) == d["boyut"], "boyut uyuşmuyor"
            if d["sha256"]:
                assert sha256_dosya(yerel) == d["sha256"], "SHA-256 uyuşmuyor (dosya bozuk)"
            meta = pq.ParquetFile(yerel).metadata
            hedef = hedef_yolu(d); os.makedirs(os.path.dirname(hedef), exist_ok=True)
            shutil.copyfile(yerel, hedef + ".part"); os.replace(hedef + ".part", hedef)
            assert os.path.getsize(hedef) == d["boyut"], "Drive kopyası eksik"
            os.remove(yerel)
            MANIFEST[d["yol"]] = {"boyut": d["boyut"], "sha256": d["sha256"], "satir": meta.num_rows,
                                  "kolonlar": meta.schema.names, "surum": REV, "dogrulandi": True,
                                  "tarih": time.strftime("%Y-%m-%d %H:%M")}
            json.dump(MANIFEST, open(MANIFEST_YOL, "w"), ensure_ascii=False, indent=1)
            print(f"{etiket} → tamam, {meta.num_rows:,} satır, {time.time()-t0:.0f} sn")
            break
        except Exception as e:
            print(f"{etiket} → deneme {deneme+1} başarısız: {type(e).__name__}: {str(e)[:120]}")
            time.sleep(5)
    else:
        HATALI.append(d["yol"])
shutil.rmtree(GECICI, ignore_errors=True)
print(f"\\nSüre: {(time.time()-t_bas)/60:.1f} dk | hatalı: {len(HATALI)}")
if HATALI:
    print("⚠ Bu dosyalar indirilemedi; bu hücreyi yeniden çalıştır:", HATALI)
satir = {}
for d in DOSYALAR:
    m = MANIFEST.get(d["yol"])
    if m: satir[d["klasor"]] = satir.get(d["klasor"], 0) + m["satir"]
print("Klasör başına satır:", satir)
RAPOR.update(hatali=HATALI, satir=satir, tamamlanan=sum(1 for d in DOSYALAR if tamam_mi(d)))
''')

code('''
# ---- 3) Mevzuat: yürürlükteki kanunlar → madde tablosu
from datasets import load_dataset
MEV_REV = HfApi().dataset_info(MEVZUAT_REPO).sha
kanun_df = load_dataset(MEVZUAT_REPO, split="train", revision=MEV_REV).to_pandas()
print("Kanun sayısı:", len(kanun_df), "| sütunlar:", list(kanun_df.columns))
MADDE = mz.maddeler_tablosu(kanun_df)
kanun_df.to_parquet(f"{MEVZUAT_DIR}/kanunlar_v1.parquet")
MADDE.to_parquet(f"{MEVZUAT_DIR}/mevzuat_maddeler_v1.parquet")
json.dump({"kaynak": MEVZUAT_REPO, "surum": MEV_REV, "tarih": time.strftime("%Y-%m-%d"), "lisans": "CC-BY-4.0 (atıf gerekli)",
           "not": "Resmî metin değildir; güncellik mevzuat.gov.tr'den kontrol edilmelidir."},
          open(f"{MEVZUAT_DIR}/kaynak_v1.json", "w"), ensure_ascii=False, indent=1)

ARS = mz.MevzuatArsivi(MADDE)
sayim = MADDE.groupby("kanun_no").size()
maddesiz = kanun_df[~kanun_df["text"].map(lambda t: bool(mz._MADDE_BAS.search(str(t))))]
print(f"Madde: {len(MADDE):,} | kanun (madde ayrıştırılan): {MADDE['kanun_no'].nunique()} | değiştirici kanun: "
      f"{int(MADDE.groupby('kanun_no')['degistirici'].first().sum())} | başlığı bulunan madde: %{(MADDE['baslik'] != '').mean()*100:.0f}")
print("Madde bulunamayan kanun:", len(maddesiz), list(maddesiz['text'].str[:60].head(5)))
TEMEL = ["ANAYASA", "TCK", "CMK", "HMK", "TBK", "TTK", "TMK", "İİK", "İYUK", "İK", "KVKK", "TKHK", "FSEK", "SGK"]
temel = {k: int(sayim.get(mz.KISALTMA[k], 0)) for k in TEMEL}
print("Temel kanunlarda madde sayısı:", temel)
ORNEK = [("ANAYASA", "2"), ("TBK", "344"), ("İK", "17"), ("TCK", "53"), ("HMK", "297"), ("BK", "125")]
ornekler = []
for k, n in ORNEK:
    g = ARS.getir(k, n)
    ornekler.append(f"{k} {n}: " + (f"[{g['baslik']}] {g['metin'][:160]}" if g["bulundu"] else f"YOK ({g['neden']})"))
print("\\n".join(ornekler))
ara_ornek = []
for q in ["kıdem tazminatı hesaplanması", "kira bedelinin tespiti", "kişisel verilerin işlenme şartları"]:
    ara_ornek.append(q + " → " + " | ".join(ARS.kunye(i) for i, _ in ARS.ara(q, k=3)))
print("\\n".join(ara_ornek))
RAPOR["mevzuat"] = {"surum": MEV_REV[:10], "kanun": len(kanun_df), "madde": len(MADDE), "maddesiz_kanun": len(maddesiz),
                    "baslik_orani": round(float((MADDE["baslik"] != "").mean()), 2), "temel": temel,
                    "ornekler": ornekler, "arama": ara_ornek}
''')

code('''
# ---- 4) AYM ve Danıştay yapı taraması (yalnızca okuma; sonuç çıkarıcı bir sonraki adımda yazılacak)
import re, pandas as pd
def klasor_ornek(klasor, n=3000):
    yollar = [hedef_yolu(d) for d in DOSYALAR if d["klasor"] == klasor and tamam_mi(d)]
    if not yollar: return None
    pf = pq.ParquetFile(yollar[0])
    kol = [c for c in ["court", "esas_no", "karar_no", "year", "text"] if c in pf.schema.names]
    parcalar, toplam = [], 0
    for i in range(pf.num_row_groups):
        p = pf.read_row_group(i, columns=kol).to_pandas(); parcalar.append(p); toplam += len(p)
        if toplam >= n: break
    return pd.concat(parcalar, ignore_index=True).head(n)

KALIPLAR = {
    "olay_ve_olgular": r"OLAY\\s+VE\\s+OLGULAR", "inceleme_gerekce": r"İNCELEME\\s+VE\\s+GEREKÇE", "hukum_basligi": r"\\bHÜKÜM\\b",
    "ihlal_edildigine": r"İHLAL\\s+EDİLDİĞİNE", "ihlal_edilmedigine": r"İHLAL\\s+EDİLMEDİĞİNE",
    "kabul_edilemez": r"KABUL\\s+EDİLEMEZ\\s+OLDUĞUNA", "dusmesine": r"DÜŞMESİNE", "iptaline": r"İPTALİNE",
    "reddine": r"REDDİNE", "onanmasina": r"ONANMASINA", "bozulmasina": r"BOZULMASINA", "kabulune": r"KABULÜNE",
}
YAPI = {}
for k in ["aym_bb", "aym_norm", "danistay"]:
    o = klasor_ornek(k)
    if o is None:
        print(k, ": dosya yok"); continue
    tx = o["text"].astype(str)
    oran = {a: round(float(tx.str.contains(d, regex=True).mean()), 3) for a, d in KALIPLAR.items()}
    YAPI[k] = {"ornek": len(o), "medyan_uzunluk": int(tx.str.len().median()), "kaliplar": oran,
               "daireler": o["court"].astype(str).value_counts().head(5).to_dict() if "court" in o else {}}
    print(f"\\n## {k}: örnek {len(o)}, medyan uzunluk {YAPI[k]['medyan_uzunluk']}")
    print("   kalıp oranları:", oran)
    r = o.iloc[len(o) // 2]
    t = str(r["text"]); h = t.rfind("HÜKÜM")
    print("   ÖRNEK BAŞ:", re.sub(r"\\s+", " ", t[:400]))
    print("   ÖRNEK SON:", re.sub(r"\\s+", " ", t[h:h + 500] if h > 0 else t[-500:]))
RAPOR["yapi"] = YAPI
''')

code('''
# ---- 5) RAPOR (kopyalayıp gönder) ve Drive'a yazma garantisi
json.dump(RAPOR, open(f"{DRIVE_DIR}/veri_raporu_v1.json", "w"), ensure_ascii=False, indent=1, default=str)
print("=== RAPOR ===")
print(json.dumps(RAPOR, ensure_ascii=False, indent=1, default=str))
print("=== RAPOR SONU ===")
drive.flush_and_unmount()      # bekleyen tüm yazmaları Drive'a gönderir
print("Drive'a yazma tamamlandı. (Drive bağlantısı kapatıldı; başka defterde yeniden bağlanır.)")
''')

nb = {"cells": cells, "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                                   "language_info": {"name": "python"}, "colab": {"provenance": []}},
      "nbformat": 4, "nbformat_minor": 0}
json.dump(nb, open(CIKTI, "w"), ensure_ascii=False, indent=1)
print("yazıldı:", CIKTI, len(cells), "hücre")
