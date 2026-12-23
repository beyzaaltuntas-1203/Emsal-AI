"""Yerel paket testi: sahte HF ile indir.py → demo.py (yerel Yargıtay dosyalarından indeks) → işleyiciler."""
import json, sys, os, types, shutil, hashlib, random, runpy
import pandas as pd
PAKET = sys.argv[1]
KOK = os.path.dirname(os.path.abspath(__file__)) + "/hy"
shutil.rmtree(KOK, ignore_errors=True); os.makedirs(KOK + "/hf")
os.environ["LEXAGENT_VERI"] = KOK + "/veri"; os.environ["LEXAGENT_N"] = "300"

random.seed(3)
SON = {"ONAMA": "hükmün ONANMASINA, {t} tarihinde oybirliğiyle karar verildi.", "BOZMA": "hükmün BOZULMASINA, {t} tarihinde oybirliğiyle karar verildi."}
KONU = {"9. Hukuk Dairesi": "Davacı işçi iş sözleşmesinin haklı neden olmadan feshedildiğini ileri sürerek kıdem ve ihbar tazminatı istemiştir. 4857 sayılı Kanun'un 17. maddesi",
        "3. Hukuk Dairesi": "Davacı kiraya veren kiracının kira bedelini ödemediğini ileri sürerek tahliye istemiştir. TBK 315",
        "12. Ceza Dairesi": "Sanık hakkında taksirle yaralama suçundan mahkumiyet. TCK 89"}
def dosya(yol, n, bas):
    rows = []
    for i in range(n):
        c = random.choice(list(KONU)); s = random.choice(list(SON)); y = random.randint(2015, 2022)
        rows.append({"id": f"{bas}{i}", "court": c, "esas_no": f"{y-1}/{bas}{i}", "karar_no": f"{y}/{bas}{i}", "karar_tarihi": f"{y}-01-01",
                     "year": y, "text": f"{c} {y-1}/{i} E. , {y}/{i} K. \"İçtihat Metni\" " + KONU[c] + " davacı Ali Kaya vekili. " + "Dosya incelendi. " * 20 + SON[s].format(t=f"1.1.{y}")})
    p = f"{KOK}/hf/{yol}"; os.makedirs(os.path.dirname(p), exist_ok=True); pd.DataFrame(rows).to_parquet(p, row_group_size=60)
dosya("data/yargitay/train-00000-of-00002.parquet", 250, 1); dosya("data/yargitay/train-00001-of-00002.parquet", 250, 2)
dosya("data/aym_bb/train-00000-of-00001.parquet", 30, 3)

import huggingface_hub as hh, gradio
class Lfs:
    def __init__(s, sha): s.sha256 = sha
class RF:
    def __init__(s, path):
        s.path = path; b = open(f"{KOK}/hf/{path}", "rb").read(); s.size = len(b); s.lfs = Lfs(hashlib.sha256(b).hexdigest())
class Api:
    def dataset_info(self, repo, revision=None):
        if revision == "kaynakta_yok":
            raise ValueError("revision not found")
        return types.SimpleNamespace(sha="rev0000000001")
    def list_repo_tree(self, repo, repo_type=None, path_in_repo="", recursive=False, revision=None):
        return [RF(os.path.relpath(os.path.join(r, f), f"{KOK}/hf")) for r, _, fs in os.walk(f"{KOK}/hf/{path_in_repo}") for f in fs]
    def list_repo_files(self, repo, repo_type=None): return []
def indir(repo, yol, repo_type=None, revision=None, local_dir=None):
    h = os.path.join(local_dir, yol); os.makedirs(os.path.dirname(h), exist_ok=True); shutil.copy(f"{KOK}/hf/{yol}", h); return h
hh.HfApi = Api; hh.hf_hub_download = indir
kv = "TÜRK BORÇLAR KANUNU\nKanun Numarası : 6098\nKabul Tarihi : 11/1/2011\nKira bedelinin belirlenmesi\nMADDE 344- (1) Kira bedeli ...\n"
dsm = types.ModuleType("datasets"); dsm.load_dataset = lambda *a, **k: types.SimpleNamespace(to_pandas=lambda: pd.DataFrame({"url": ["u"], "text": [kv]}))
sys.modules["datasets"] = dsm
sys.modules["sentence_transformers"] = None

print("######## indir.py"); G1 = runpy.run_path(f"{PAKET}/backend/indir.py", run_name="__main__")
assert G1["RAPOR"]["satir"] == {"yargitay": 500, "aym_bb": 30}, G1["RAPOR"]["satir"]
assert G1["REV"] == G1["REV_SABIT"] and G1["MEV_REV"] == G1["MEV_REV_SABIT"], "veri sürümü sabitlenmedi"
assert not os.path.exists(KOK + "/veri/_gecici"), "geçici klasör silinmeli"
print("######## indir.py ikinci kez (atlamalı)"); G1 = runpy.run_path(f"{PAKET}/backend/indir.py", run_name="__main__")
print("######## indir.py: sabit sürüm kaynakta yoksa en güncele geçer")
os.environ["LEXAGENT_HF_SURUM"] = "kaynakta_yok"
G2 = runpy.run_path(f"{PAKET}/backend/indir.py", run_name="__main__"); del os.environ["LEXAGENT_HF_SURUM"]
assert G2["REV"] == "rev0000000001", G2["REV"]
print("######## demo.py"); G = runpy.run_path(f"{PAKET}/frontend/demo.py", run_name="test")
assert G["VERI_YOLU"].endswith("pilot_islenmis_yerel.parquet") and len(G["df"]) == 300, (G["VERI_YOLU"], len(G["df"]))
assert set(G["df"]["id"].str[0]) == {"1", "2"}, "örneklem iki dosyaya yayılmalı"
m, t, iz, idx = G["emsal_ara"]("işçinin kıdem tazminatı, haksız fesih", [], 0, 5)
assert "9. Hukuk" in t["Künye"].iloc[0] and "[İSİM]" in G["karar_ac"](1, idx)
print(t[["Künye", "Sonuç"]].to_string(index=False))
# v2: indir.py'nin ürettiği GERÇEK biçimdeki mevzuat tablosu demo tarafından yüklenmeli
assert G["MEV"] is not None and G["MEV"].getir("TBK", "344")["bulundu"], "mevzuat yüklenmedi"
assert "TBK m. 344" in G["mevzuat_ara"]("TBK 344", [], 5)[0]
kd = G["karar_ac"](1, idx)
assert "İK 17" in kd and "kanun veri setinde yok" in kd, kd     # '4857 sayılı Kanun'un 17. maddesi' kalıbı + tabloda yok uyarısı
print("karar maddeleri:", kd[kd.index("**Atıf"):][:200].replace("\n", " "))
print("######## demo.py ikinci açılış (önbellek)"); G = runpy.run_path(f"{PAKET}/frontend/demo.py", run_name="test")
assert G["VERI_YOLU"].endswith("pilot_islenmis_yerel.parquet")
# ---- proje arkadaşı senaryosu: yalnızca hazır veri paketi (ham karar dosyaları YOK) → demo hazır indeksle açılmalı
print("######## demo.py: yalnızca hazır veri paketiyle (ham veri yok)")
import subprocess
ARK = KOK + "/arkadas_veri"
os.makedirs(ARK + "/mevzuat")
for f in ["pilot_islenmis_yerel.parquet", "aym_islenmis_v1.parquet", "mevzuat/kanunlar_v1.parquet", "mevzuat/mevzuat_maddeler_v2.parquet"]:
    if os.path.exists(f"{KOK}/veri/{f}"):
        shutil.copy(f"{KOK}/veri/{f}", f"{ARK}/{f}")
for f in os.listdir(KOK + "/veri"):
    if f.startswith("emb_") and f.endswith(".npy"):
        shutil.copy(f"{KOK}/veri/{f}", f"{ARK}/{f}")
os.environ["LEXAGENT_VERI"] = ARK
G3 = runpy.run_path(f"{PAKET}/frontend/demo.py", run_name="test")
assert G3["VERI_YOLU"].endswith("pilot_islenmis_yerel.parquet") and len(G3["df"]) == 300, G3["VERI_YOLU"]
assert G3["MEV"] is not None, "hazır pakette mevzuat açılmalı"
assert not os.path.isdir(ARK + "/hf_veri"), "ham veri indirilmemeliydi"
print("\nHARNESS GEÇTİ: yerel")
