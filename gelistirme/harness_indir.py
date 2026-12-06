"""Colab taklidi: indirme defteri. Senaryo: 'tam' | 'yarida' (ilk koşu bir dosyada bozuk SHA verir, ikinci koşu tamamlar) | 'yer' (Drive dolu)."""
import json, sys, os, types, shutil, re, hashlib, random
import pandas as pd, numpy as np
NB, SEN = sys.argv[1], sys.argv[2]
KOK = os.path.dirname(os.path.abspath(__file__)) + f"/hi_{SEN}"
shutil.rmtree(KOK, ignore_errors=True)
for d in ("run", "drive", "hf", "content"): os.makedirs(f"{KOK}/{d}")
os.chdir(KOK + "/run"); sys.path.insert(0, KOK + "/run")

# sahte HF deposu
random.seed(0)
def yaz(yol, df):
    p = f"{KOK}/hf/{yol}"; os.makedirs(os.path.dirname(p), exist_ok=True); df.to_parquet(p, row_group_size=50)
aym = ("TÜRKİYE CUMHURİYETİ ANAYASA MAHKEMESİ İKİNCİ BÖLÜM KARAR A.B. BAŞVURUSU I. BAŞVURUNUN KONUSU Başvuru, adil yargılanma hakkının ihlal edildiği iddiasına ilişkindir. "
       "III. OLAY VE OLGULAR Başvurucu ... IV. İLGİLİ HUKUK ... V. İNCELEME VE GEREKÇE ... VI. HÜKÜM Açıklanan gerekçelerle; A. Adil yargılanma hakkının ihlal edildiğine ilişkin iddianın KABUL EDİLEBİLİR OLDUĞUNA, "
       "B. Anayasa'nın 36. maddesinde güvence altına alınan adil yargılanma hakkının İHLAL EDİLDİĞİNE, oybirliğiyle karar verildi.")
for yol, n, metin in [("data/yargitay/train-00000-of-00002.parquet", 120, "9. Hukuk Dairesi ... hükmün ONANMASINA karar verildi."),
                      ("data/yargitay/train-00001-of-00002.parquet", 80, "3. Hukuk Dairesi ... hükmün BOZULMASINA karar verildi."),
                      ("data/aym_bb/train-00000-of-00001.parquet", 60, aym),
                      ("data/aym_norm/train-00000-of-00001.parquet", 20, "Norm denetimi ... kuralın İPTALİNE ... HÜKÜM ... REDDİNE"),
                      ("data/danistay/train-00000-of-00001.parquet", 40, "Danıştay 10. Daire ... İdare mahkemesi kararının ONANMASINA")]:
    yaz(yol, pd.DataFrame({"id": [f"{yol}{i}" for i in range(n)], "court": [yol.split("/")[1]] * n, "esas_no": ["2020/1"] * n,
                           "karar_no": ["2021/2"] * n, "year": [2021] * n, "text": [metin + f" {i}" for i in range(n)]}))
open(f"{KOK}/hf/README.md", "w").write("x")

class Lfs:
    def __init__(s, sha): s.sha256 = sha
class RF:
    def __init__(s, path):
        s.path = path; s.size = os.path.getsize(f"{KOK}/hf/{path}")
        s.lfs = Lfs(hashlib.sha256(open(f"{KOK}/hf/{path}", "rb").read()).hexdigest())
import huggingface_hub as hh
SAYAC = {"bozuk": 1 if SEN == "yarida" else 0}
class Api:
    def dataset_info(self, repo): return types.SimpleNamespace(sha="abc123def4567890")
    def list_repo_tree(self, repo, repo_type=None, path_in_repo="", recursive=False, revision=None):
        out = []
        for r, _, fs in os.walk(f"{KOK}/hf/{path_in_repo}"):
            for f in fs: out.append(RF(os.path.relpath(os.path.join(r, f), f"{KOK}/hf")))
        return out
def indir(repo, yol, repo_type=None, revision=None, local_dir=None):
    assert revision == "abc123def4567890"
    h = os.path.join(local_dir, yol); os.makedirs(os.path.dirname(h), exist_ok=True)
    shutil.copy(f"{KOK}/hf/{yol}", h)
    if "aym_bb" in yol and SAYAC["bozuk"] > 0:           # ağ bozulması taklidi: 3 denemede de bozuk
        open(h, "ab").write(b"x");
    return h
hh.HfApi = Api; hh.hf_hub_download = indir

# sahte datasets (mevzuat)
anayasa = ("TÜRKİYE CUMHURİYETİ ANAYASASI\nKanun Numarası : 2709\nKabul Tarihi : 18/10/1982\nI. Devletin şekli\nMadde 1 – Türkiye Devleti bir Cumhuriyettir.\n"
           "II. Cumhuriyetin nitelikleri\nMadde 2 – Türkiye Cumhuriyeti ... sosyal bir hukuk Devletidir.\n")
tbk = ("TÜRK BORÇLAR KANUNU\nKanun Numarası : 6098\nKabul Tarihi : 11/1/2011\nKira bedelinin belirlenmesi\nMADDE 344- (1) Kira bedeli tüketici fiyat endeksi ...\n")
ik = ("İŞ KANUNU Kanun Numarası : 4857 Kabul Tarihi : 22/5/2003 MADDE 17- (1) Belirsiz süreli iş sözleşmelerinin feshinden önce durumun bildirilmesi gerekir. kıdem tazminatı")
kv = ("KİŞİSEL VERİLERİN KORUNMASI KANUNU\nKanun Numarası : 6698\nKabul Tarihi : 24/3/2016\nKişisel verilerin işlenme şartları\nMADDE 5- (1) Kişisel veriler ilgili kişinin açık rızası olmaksızın işlenemez.\n")
eski = "OSMANLI DÖNEMİ BİR KANUN Kanun Numarası : 7 Kabul Tarihi : 1/1/1338 Birinci fıkra metni."
class DS:
    def to_pandas(self): return pd.DataFrame({"url": ["u"] * 5, "text": [anayasa, tbk, ik, kv, eski], "law_number": [2709, 6098, 4857, 6698, 7],
                                               "acceptance_date": ["x"] * 5, "source": ["mevzuat.gov.tr"] * 5})
dsm = types.ModuleType("datasets"); dsm.load_dataset = lambda repo, split=None, revision=None: DS()
sys.modules["datasets"] = dsm

g = types.ModuleType("google"); gc = types.ModuleType("google.colab")
gc.drive = types.SimpleNamespace(mount=lambda p: print("[sahte] bağlandı"), flush_and_unmount=lambda: print("[sahte] flush"))
sys.modules.update({"google": g, "google.colab": gc})
if SEN == "yer":
    _du = shutil.disk_usage
    shutil.disk_usage = lambda p: types.SimpleNamespace(total=10, used=10, free=1000) if "drive" in str(p) else _du(p)

def kos():
    nb = json.load(open(NB)); G = {"__name__": "__main__"}
    for j, c in enumerate(nb["cells"]):
        if c["cell_type"] != "code": continue
        src = "".join(c["source"])
        if src.startswith("%%writefile"):
            a, b = src.split("\n", 1); open(a.split()[1], "w").write(b); continue
        src = src.replace("/content/drive/MyDrive/lexagent", KOK + "/drive").replace('"/content/hf_gecici"', f'"{KOK}/content/tmp"').replace('"/content"', f'"{KOK}/content"')
        src = re.sub(r"subprocess\.check_call\(.*?\]\)", "pass", src, flags=re.S)
        print(f"\n===== HÜCRE {j} =====")
        exec(compile(src, f"h{j}", "exec"), G)
    return G

if SEN == "yer":
    try:
        kos(); raise AssertionError("yer kontrolü durdurmadı")
    except SystemExit as e:
        print("BEKLENEN DURMA:", str(e)[:120]); print("HARNESS GEÇTİ: yer"); sys.exit(0)
G = kos()
if SEN == "yarida":
    assert G["HATALI"] == ["data/aym_bb/train-00000-of-00001.parquet"], G["HATALI"]
    assert not os.path.exists(f"{KOK}/drive/hf_veri/data/aym_bb/train-00000-of-00001.parquet"), "bozuk dosya Drive'a yazılmamalı"
    print("\n######## İKİNCİ KOŞU (ağ düzeldi) ########")
    SAYAC["bozuk"] = 0
    G = kos()
    assert G["HATALI"] == []
R = G["RAPOR"]
assert R["satir"] == {"yargitay": 200, "aym_bb": 60, "aym_norm": 20, "danistay": 40}, R["satir"]
assert R["mevzuat"]["temel"]["ANAYASA"] == 2 and R["mevzuat"]["temel"]["TBK"] == 1 and R["mevzuat"]["maddesiz_kanun"] == 1
assert R["yapi"]["aym_bb"]["kaliplar"]["olay_ve_olgular"] == 1.0 and R["yapi"]["aym_bb"]["kaliplar"]["ihlal_edildigine"] == 1.0
assert os.path.exists(f"{KOK}/drive/mevzuat/mevzuat_maddeler_v1.parquet") and os.path.exists(f"{KOK}/drive/veri_raporu_v1.json")
man = json.load(open(f"{KOK}/drive/hf_veri/manifest_v1.json")); assert len(man) == 5 and all(v["dogrulandi"] for v in man.values())
assert not [f for r, _, fs in os.walk(f"{KOK}/drive") for f in fs if f.endswith(".part")]
print("\nHARNESS GEÇTİ:", SEN)
