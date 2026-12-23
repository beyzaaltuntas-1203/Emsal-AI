import json, sys, os
D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # depo kökü: modüllerin TEK kaynağı
core = open(f"{D}/backend/lexagent_core.py").read().rstrip() + "\n"
agents = open(f"{D}/backend/lexagent_agents.py").read().rstrip() + "\n"
mevz = open(f"{D}/backend/lexagent_mevzuat.py").read().rstrip() + "\n"
aym = open(f"{D}/backend/lexagent_aym.py").read().rstrip() + "\n"
CIKTI = sys.argv[1]

def L(t): return t.strip("\n").splitlines(True)
cells = []
def md(t): cells.append({"cell_type": "markdown", "metadata": {}, "source": L(t)})
def code(t): cells.append({"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": L(t)})

md("""
# EmsalAI — Taslak Site (v6)
Emsal arama · **mevzuat (madde arama/getirme)** · sözleşme ön tarama · dilekçe/ihtarname taslağı · koordinatör ajan. Tek not defteri.

**v6'da yeni:** ürün adı EmsalAI.

**v4'te yeni:** mevzuat sekmesinde **anlamsal arama** (hazır gömme dosyası `mevzuat_emb_*.npy` varsa): "haksız fiil", "mobbing" gibi
kanunda birebir geçmeyen ifadelerle de doğru maddeyi bulur. 35 bilinen soruda doğru madde ilk 10'da: 29/35 → 33/35.
AYM araması BM25 ile kalır (ölçümde anlamsal arama AYM sonuç sıralamasını iyileştirmedi).

**v3'te gelen:** 🏛️ AYM bireysel başvuru sekmesi (olay anlatımından benzer kararlar ve ihlal / ihlal yok / kabul edilemez dağılımı);
mevzuat maddeleri gerçek metne göre yeniden bölündü (madde başlıkları, doğru madde sayıları, üst bölüm adları), mevzuat araması iyileştirildi.

**v2'de gelen:** Mevzuat sekmesi; emsal sonuçlarında ve açılan kararda atıf yapılan maddelerin metni; taslakta HUKUKİ NEDENLER
yalnızca mevzuat tablosunda doğrulanmış madde metinlerinden; Denetçi tabloda olmayan / mülga madde atıflarını işaretler;
sözleşme işaretleri ilgili olabilecek TBK/TTK/HMK maddeleriyle eşleştirilir.

**Nasıl çalıştırılır**
1. (Önerilir) **Çalışma zamanı → Çalışma zamanı türünü değiştir → T4 GPU**. GPU yoksa da çalışır, yalnızca ilk kurulum daha yavaş olur.
2. **Çalışma zamanı → Tümünü çalıştır.** Drive izni sorulursa onay ver.
3. En alttaki hücre bir **demo bağlantısı** verir (`https://….gradio.live`). Sunumda bu bağlantıyı tarayıcıda aç.

**Veri:** Önce Drive'daki `lexagent/pilot_islenmis_full.parquet` (pilot hattı v1_4'ün çıktısı) aranır.
Yoksa Hugging Face'ten küçük bir örneklem (varsayılan 3.000 Yargıtay kararı) indirilip işlenir ve Drive'a kaydedilir; sonraki açılışlar hızlıdır.
**Mevzuat:** `lexagent/mevzuat/kanunlar_v1.parquet` (veri indirme defterinin çıktısı, ham kanun metinleri). Demo bunu ilk açılışta güncel bölücüyle
maddelere ayırıp `mevzuat_maddeler_v2.parquet` olarak kaydeder (≈5 sn). Mevzuat dosyası yoksa demo mevzuat özellikleri kapalı olarak çalışır.

**Gizlilik:** Demo bağlantısı 72 saat açık kalır ve bağlantıyı bilen herkes erişebilir. Demoya gerçek müvekkil bilgisi girme.
Bağlantı istemiyorsan AYARLAR'da `PAYLAS = False` yap; arayüz not defterinin içinde açılır.
""")

code('''
# ===================== AYARLAR (yalnızca bu hücreyi düzenle) =====================
DRIVE_DIR = "/content/drive/MyDrive/lexagent"
REPO = "mrfg/turkish-court-decisions"
VERI_TERCIH = ["full", "smoke", "demo_mini"]   # Drive'da aranacak işlenmiş veri sırası
MINI_N = 3000          # Drive'da veri yoksa Hugging Face'ten çekilecek karar sayısı
MIN_N = 20             # sonuç dağılımı göstermek için asgari esasa ilişkin emsal sayısı
PAYLAS = True          # True: herkese açık geçici bağlantı (72 saat). False: yalnızca not defteri içinde
MEVZUAT_YOLU = f"{DRIVE_DIR}/mevzuat/mevzuat_maddeler_v1.parquet"   # veri indirme defterinin ürettiği madde tablosu (eski bölücü)
KANUN_YOLU = f"{DRIVE_DIR}/mevzuat/kanunlar_v1.parquet"             # ham kanun metinleri (veri indirme defterinin çıktısı)
MEVZUAT_YOLU_V2 = f"{DRIVE_DIR}/mevzuat/mevzuat_maddeler_v2.parquet" # demo bunu ham metinden güncel bölücüyle kendisi üretir
LLM_MODEL = "claude-sonnet-5-5"   # isteğe bağlı taslak iyileştirme için (Anthropic API anahtarı gerekir)
''')

code('''
import subprocess, sys, os, time, json, hashlib, importlib
subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", "gradio>=4.44", "sentence-transformers",
                       "python-docx", "pypdf", "anthropic"])
from google.colab import drive
drive.mount("/content/drive")
os.makedirs(DRIVE_DIR, exist_ok=True)
API_ANAHTARI = None
try:
    from google.colab import userdata
    API_ANAHTARI = userdata.get("ANTHROPIC_API_KEY")   # Colab sol menü → 🔑 Gizli anahtarlar (isteğe bağlı)
except Exception:
    pass
print("Kurulum tamam. LLM anahtarı:", "var" if API_ANAHTARI else "yok (taslaklar kural tabanlı üretilir; arayüzden de girilebilir)")
''')

cells.append({"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [],
              "source": L("%%writefile lexagent_core.py\n" + core)})
cells.append({"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [],
              "source": L("%%writefile lexagent_agents.py\n" + agents)})
cells.append({"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [],
              "source": L("%%writefile lexagent_mevzuat.py\n" + mevz)})
cells.append({"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [],
              "source": L("%%writefile lexagent_aym.py\n" + aym)})

code('''
import lexagent_core as lx, lexagent_mevzuat as mz, lexagent_agents as ag, lexagent_aym as am
importlib.reload(lx); importlib.reload(mz); importlib.reload(ag); importlib.reload(am)
lx.selftest(); mz.selftest(); ag.selftest(); am.selftest()      # dört modül de kendini sınar; hata varsa burada durur
import shutil
for f in ("lexagent_core.py", "lexagent_agents.py", "lexagent_mevzuat.py", "lexagent_aym.py"):
    shutil.copy(f, f"{DRIVE_DIR}/{f}")
''')

code('''
import pandas as pd, numpy as np, pyarrow.parquet as pq

def s_(x):
    return "" if x is None or (isinstance(x, float) and x != x) else str(x)

def isle(h):
    """Pilot hattıyla AYNI işleme (sonuç, metadata, atıf, arama metni)."""
    h = h.copy()
    s = h["text"].map(lx.sonuc_cikar)
    h["sonuc"] = s.map(lambda x: x[0])
    h["farkli"] = s.map(lambda x: ",".join(x[1]))
    h["muhalefet"] = s.map(lambda x: x[2])
    h["karma"] = h["farkli"].str.contains(",")
    m = h["text"].map(lx.baslik_meta)
    h["suc"] = m.map(lambda x: x["suc"]); h["alt_hukum"] = m.map(lambda x: x["alt_hukum"])
    h["atif"] = h["text"].map(lambda t: " | ".join(lx.atif_cikar(t)))
    h["ret_metni"] = h["text"].map(lx.retrieval_metni)
    al = h["text"].map(lx.etiket_alani)
    h["konu_etiket"] = al.map(lambda x: x["konu"]); h["karar_sonu"] = al.map(lambda x: x["karar_sonu"])
    h["son_metin"] = h["text"].str[-1200:]
    return h.drop(columns=["text"])

def mini_veri_olustur(n=MINI_N, seed=42):
    """Drive'da işlenmiş veri yoksa: Hugging Face'teki en son Yargıtay dosyasından n karar çeker ve işler."""
    from huggingface_hub import HfApi, hf_hub_download
    tum = HfApi().list_repo_files(REPO, repo_type="dataset")
    dosyalar = sorted(f for f in tum if f.startswith("data/yargitay/") and f.endswith(".parquet"))
    assert dosyalar, "Hugging Face'te Yargıtay dosyası bulunamadı."
    dosya = dosyalar[-1]
    print("İndiriliyor (bir kez):", dosya)
    pf = pq.ParquetFile(hf_hub_download(REPO, dosya, repo_type="dataset"))
    kol = ["id", "court", "esas_no", "karar_no", "karar_tarihi", "year", "text"]
    parcalar, toplam = [], 0
    for i in range(pf.num_row_groups):
        p = pf.read_row_group(i, columns=kol).to_pandas()
        p = p[p["text"].astype(str).str.len() >= 300]
        p = p[p["court"].astype(str).str.contains("Hukuk Dairesi|Ceza Dairesi|Genel Kurul", na=False)]
        parcalar.append(p); toplam += len(p)
        if toplam >= n * 3:
            break
    ham = pd.concat(parcalar, ignore_index=True).drop_duplicates(subset=["court", "esas_no", "karar_no"])
    if len(ham) > n:
        ham = ham.sample(n, random_state=seed)
    ham["text"] = ham["text"].map(lambda t: s_(t) if len(s_(t)) <= 60000 else s_(t)[:30000] + "\\n" + s_(t)[-30000:])
    return isle(ham.reset_index(drop=True))

VERI_YOLU = None
for m in VERI_TERCIH:
    y = f"{DRIVE_DIR}/pilot_islenmis_{m}.parquet"
    if os.path.exists(y):
        VERI_YOLU = y; break
if VERI_YOLU:
    df = pd.read_parquet(VERI_YOLU); print("Drive'dan yüklendi:", VERI_YOLU)
else:
    print("Drive'da işlenmiş veri yok; mini örneklem oluşturuluyor (birkaç dakika).")
    t0 = time.time()
    df = mini_veri_olustur()
    VERI_YOLU = f"{DRIVE_DIR}/pilot_islenmis_demo_mini.parquet"
    df.to_parquet(VERI_YOLU)
    print(f"Mini veri hazır ve Drive'a kaydedildi ({time.time()-t0:.0f} sn).")

gerekli = ["id", "court", "esas_no", "karar_no", "karar_tarihi", "year", "sonuc", "karma", "atif", "ret_metni", "suc", "alt_hukum"]
eksik = [k for k in gerekli if k not in df.columns]
assert not eksik, f"İşlenmiş veride eksik sütun: {eksik}. Pilot hattı v1_4'ü yeniden çalıştır veya dosyayı sil (mini veri oluşturulur)."
df = df.reset_index(drop=True)
df["karma"] = df["karma"].astype(bool)
print(f"Karar: {len(df)} | daire: {df['court'].nunique()} | yıllar: {int(df['year'].min())}-{int(df['year'].max())}")
print("Sonuç dağılımı:", df["sonuc"].value_counts().to_dict())
''')

code('''
try:
    import torch
    GPU = bool(torch.cuda.is_available())
except Exception:
    GPU = False

def emb_yolu(model_adi):
    ek = hashlib.md5((model_adi + "|".join(df["id"].astype(str))).encode()).hexdigest()[:10]
    return f"{DRIVE_DIR}/emb_{ek}.npy"     # pilot hattıyla aynı önbellek adı

ADAYLAR = ["intfloat/multilingual-e5-base", "intfloat/multilingual-e5-small"]
onbellekli = [m for m in ADAYLAR if os.path.exists(emb_yolu(m))]
MODEL_ADI = onbellekli[0] if onbellekli else ("intfloat/multilingual-e5-base" if GPU else "intfloat/multilingual-e5-small")
print("GPU:", GPU, "| önbellekte gömme:", onbellekli or "yok", "| kullanılacak model:", MODEL_ADI)

try:
    from sentence_transformers import SentenceTransformer
    _model = SentenceTransformer(MODEL_ADI, device="cuda" if GPU else "cpu")
    _model.max_seq_length = 384 if GPU else 192
    def enc_doc(L):
        return _model.encode(["passage: " + x for x in L], batch_size=64 if GPU else 16, normalize_embeddings=True,
                             show_progress_bar=True, convert_to_numpy=True).astype("float32")
    def enc_q(q):
        return _model.encode("query: " + q, normalize_embeddings=True, convert_to_numpy=True).astype("float32")
    if onbellekli:
        EMB = np.load(emb_yolu(MODEL_ADI)); print("Gömmeler önbellekten yüklendi.")
    else:
        belge = [f"{s_(r.court)}. {s_(r.suc)} {s_(r.alt_hukum)}. {s_(r.ret_metni)}" for r in df.itertuples()]
        t0 = time.time()
        EMB = enc_doc(belge); np.save(emb_yolu(MODEL_ADI), EMB)
        print(f"Gömmeler üretildi ve Drive'a kaydedildi ({time.time()-t0:.0f} sn).")
    if EMB.shape[0] != len(df) or EMB.shape[1] != len(enc_q("deneme")):
        raise ValueError(f"Önbellek uyumsuz: {EMB.shape} / {len(df)} karar")
except Exception as e:
    # Model indirilemezse/uyumsuzsa: sözcüksel yedek kodlayıcı (önbellek KULLANILMAZ, boyutlar karışmasın)
    print("⚠ Anlamsal model kullanılamadı, yedek kodlayıcıya geçildi:", type(e).__name__, str(e)[:120])
    MODEL_ADI = "stub-hash (yedek)"
    enc_q = lx.stub_encoder(256)
    EMB = enc_q([f"{s_(r.court)}. {s_(r.suc)} {s_(r.alt_hukum)}. {s_(r.ret_metni)}" for r in df.itertuples()])

ARAMA = lx.Arama(ag.belge_tokenlari(df), EMB, enc_q)
ARS = ag.Arastirmaci(df, ARAMA, min_n=MIN_N)
_d = ag.arama_ajani(ARS, "işçinin iş akdi haklı neden olmadan feshedildi, kıdem ve ihbar tazminatı talep ediyor", k=3)
print("İndeks hazır:", ARAMA.N, "karar | model:", MODEL_ADI)
print("Deneme araması:"); print(_d["tablo"][["Künye", "Sonuç"]].to_string(index=False))
''')

code('''
# ---- Mevzuat tablosu (madde düzeyinde). Yoksa mevzuat özellikleri kapalı çalışır.
# Öncelik: güncel bölücüyle üretilmiş v2 tablosu → yoksa ham kanun metinlerinden bir kez üret (≈5 sn) → yoksa eski v1 tablosu.
MEV = None
def _mevzuat_tablosu():
    if os.path.exists(MEVZUAT_YOLU_V2):
        x = pd.read_parquet(MEVZUAT_YOLU_V2)
        if "bolucu_surum" in x.columns and str(x["bolucu_surum"].iat[0]) == mz.BOLUCU_SURUM:
            return x, "kayıtlı v2 tablosu"
    if os.path.exists(KANUN_YOLU):
        x = mz.maddeler_tablosu(pd.read_parquet(KANUN_YOLU, columns=["text", "url"]))
        x["bolucu_surum"] = mz.BOLUCU_SURUM
        x.to_parquet(MEVZUAT_YOLU_V2)
        return x, f"ham metinden yeniden bölündü (bölücü {mz.BOLUCU_SURUM}) ve kaydedildi"
    if os.path.exists(MEVZUAT_YOLU):
        return pd.read_parquet(MEVZUAT_YOLU), "⚠ eski v1 tablosu (başlıklar eksik olabilir; ham kanun dosyası bulunamadı)"
    return None, ""
t0 = time.time()
_md, _kaynak = _mevzuat_tablosu()
if _md is not None:
    MEV = mz.MevzuatArsivi(_md); del _md
    print("Mevzuat kaynağı:", _kaynak)
    print(f"Mevzuat yüklendi: {MEV.df['kanun_no'].nunique()} kanun, {len(MEV.df):,} madde, başlıklı %{(MEV.df['baslik'] != '').mean()*100:.0f} ({time.time()-t0:.0f} sn)")
    for _a, _no in [("Anayasa", 2709), ("TBK", 6098), ("TCK", 5237), ("HMK", 6100)]:
        _x = MEV.df[(MEV.df["kanun_no"] == _no) & (MEV.df["tur"] == "madde")]
        print(f"  {_a}: {len(_x)} madde" + ("" if len(_x) else "  ⚠ tabloda yok"))
    _g = MEV.getir("TBK", "344")
    print("  Deneme: TBK m. 344 →", (_g["baslik"] or "(başlıksız)") if _g["bulundu"] else _g["neden"])
else:
    print("⚠ Mevzuat tablosu bulunamadı:", KANUN_YOLU)
    print("  Mevzuat sekmesi ve madde doğrulama kapalı. Açmak için önce veri indirme defterini çalıştırın.")
''')

code('''
# ---- AYM bireysel başvuru kararları (olay anlatımlı). İlk açılışta işlenir ve kaydedilir; sonra saniyeler sürer.
AYM = None
AYM_YOLU = f"{DRIVE_DIR}/aym_islenmis_v1.parquet"
_aym_ham = sorted(os.path.join(r, f) for r, _, fs in os.walk(f"{DRIVE_DIR}/hf_veri/data/aym_bb") for f in fs if f.endswith(".parquet"))
try:
    t0 = time.time()
    if os.path.exists(AYM_YOLU):
        AYM = pd.read_parquet(AYM_YOLU)
        if "aym_surum" not in AYM.columns or str(AYM["aym_surum"].iat[0]) != am.ISLEME_SURUM:
            AYM = None                                   # eski sürümle işlenmiş: yeniden işle
    if AYM is None and _aym_ham:
        print(f"AYM kararları işleniyor ({len(_aym_ham)} dosya, satır grubu satır grubu; bir kez, ≈1–3 dk)...")
        AYM = am.aym_isle_parquet(_aym_ham)
        AYM["aym_surum"] = am.ISLEME_SURUM
        AYM.to_parquet(AYM_YOLU)
    if AYM is not None:
        AYM = AYM.reset_index(drop=True)
        AYM_BM25 = lx.BM25(am.aym_belge_tokenlari(AYM))
        print(f"AYM hazır: {len(AYM):,} karar ({time.time()-t0:.0f} sn) | sonuç: {AYM['sonuc'].value_counts().to_dict()}")
    else:
        print("⚠ AYM bireysel başvuru dosyası yok (hf_veri/data/aym_bb). AYM sekmesi kapalı.")
except Exception as e:
    AYM = None
    print("⚠ AYM verisi yüklenemedi, sekme kapalı:", type(e).__name__, str(e)[:150])
''')

code('''
# ---- Anlamsal mevzuat araması (isteğe bağlı): hazır gömme dosyası (mevzuat_emb_*.npy) varsa bağlanır.
# AYM araması BM25 ile kalır: ölçümde anlamsal arama AYM sonuç sıralamasını iyileştirmedi (lexagent_aym notu).
# Dosya adı veriyle birebir eşleşmezse KULLANILMAZ (yanlış satıra yanlış vektör olmasın). Yoksa arama yalnızca BM25 ile çalışır.
ANLAM_MODEL, ANLAM_UZUNLUK = "intfloat/multilingual-e5-small", 256
enc_anlam = None
try:
    from sentence_transformers import SentenceTransformer
    _km = _model if MODEL_ADI == ANLAM_MODEL else SentenceTransformer(ANLAM_MODEL, device="cuda" if GPU else "cpu")
    enc_anlam = lambda q: _km.encode("query: " + q, normalize_embeddings=True, convert_to_numpy=True).astype("float32")
except Exception as e:
    print("Anlamsal arama kapalı (model yüklenemedi):", type(e).__name__, str(e)[:100])
if enc_anlam is not None and MEV is not None:
    _y = f"{DRIVE_DIR}/mevzuat_emb_{mz.gomme_anahtari(MEV.df, ANLAM_MODEL, ANLAM_UZUNLUK)}.npy"
    if os.path.exists(_y):
        MEV.anlamsal_bagla(np.load(_y), enc_anlam); print("Mevzuat: anlamsal arama AÇIK")
    else:
        print("Mevzuat: yalnızca BM25 (gömme dosyası yok:", os.path.basename(_y) + ")")
''')

code(r'''
import gradio as gr, tempfile, traceback

DAIRE_LISTESI = sorted(df["court"].astype(str).unique().tolist())
ORNEK_SOZLESME = """HİZMET SÖZLEŞMESİ

Madde 1- Konu
İşbu sözleşme, Hizmet Alan'ın bilgi işlem altyapısına ilişkin bakım ve destek hizmetlerinin Hizmet Veren tarafından sağlanmasını düzenler.

Madde 2- Süre
Sözleşme imza tarihinden itibaren bir yıl süreyle geçerlidir. Taraflardan biri süre bitiminden önce bildirimde bulunmadıkça sözleşme kendiliğinden bir yıl uzar.

Madde 3- Fesih
Hizmet Alan, herhangi bir gerekçe göstermeksizin sözleşmeyi tek taraflı olarak feshedebilir. Bu durumda Hizmet Veren hiçbir tazminat talep edemez.

Madde 4- Cezai Şart
Hizmetin geç ifası halinde, gecikilen her gün için aylık hizmet bedelinin %5'i oranında cezai şart ödenir.

Madde 5- Sorumluluk
Hizmet Alan, sistemlerde meydana gelebilecek hiçbir zarardan sorumlu tutulamaz.

Madde 6- Ödeme
Hizmet bedeli her ayın 10'una kadar ödenir. Geciken ödemeler için aylık %3 gecikme faizi uygulanır.

Madde 7- Uyuşmazlık
Bu sözleşmeden doğacak uyuşmazlıklarda İstanbul Merkez Mahkemeleri ve İcra Daireleri yetkilidir.
"""
ORNEK_OLAY = ("Müvekkil işçi 6 yıl çalıştıktan sonra işveren tarafından performans düşüklüğü gerekçesiyle, savunması alınmadan "
              "ve yazılı bildirim yapılmadan işten çıkarılmıştır. Kıdem ve ihbar tazminatı ile fazla mesai alacağı talep edilmektedir.")

def guvenli(f):
    """Sunumda arayüz çökmesin: hata, kullanıcıya düz metin olarak gösterilir."""
    import functools
    @functools.wraps(f)
    def sar(*a):
        try:
            return f(*a)
        except Exception as e:
            traceback.print_exc()
            msg = f"⚠ İşlem tamamlanamadı: {type(e).__name__}: {str(e)[:200]}"
            n = sar.cikti_sayisi
            return (msg,) + (None,) * (n - 1) if n > 1 else msg
    sar.cikti_sayisi = 1
    return sar

BOS_TABLO = pd.DataFrame({"Bilgi": ["Bu istek için tablo yok."]})

def _iz(iz): return ag.iz_metni(iz)

def _not(baslik, metin):
    """Uzun yöntem notlarını sonuç metninin altına katlanmış olarak ekler."""
    return f"\n\n<details><summary>{baslik}</summary>\n\n{metin}\n\n</details>"

MEV_YOK = ("⚠ **Mevzuat tablosu yüklenmedi.** Bu özellik için önce veri indirme adımını çalıştırın "
           "(`mevzuat/mevzuat_maddeler_v1.parquet` oluşur), sonra demoyu yeniden başlatın.")

def emsal_ara(olay, daireler, yil_min, k):
    if not (olay or "").strip():
        return "Lütfen olayı anlatın.", None, "", []
    y = int(yil_min) if yil_min else None
    r = ag.arama_ajani(ARS, olay, k=int(k), daireler=daireler or None, yil_min=y, mev=MEV, dogrulama_notu="")
    return r["md"] + _not("Yöntem notu", ag.DOGRULAMA_NOTU), r["tablo"], _iz(r["iz"]), r["ham"]["idx"]

def karar_ac(sira, idx_listesi):
    if not idx_listesi:
        return "Önce bir arama yapın."
    s = int(sira or 1)
    if not 1 <= s <= len(idx_listesi):
        return f"Sıra 1 ile {len(idx_listesi)} arasında olmalı."
    i = idx_listesi[s - 1]; r = df.iloc[i]
    konu = s_(r.get("konu_etiket", "")) or s_(r["ret_metni"])[:900]
    son = s_(r.get("karar_sonu", "")) or s_(r.get("son_metin", ""))
    return (f"### {ag.kunye(df, i)}\n**Çıkarılan sonuç:** {ag.SONUC_ADI.get(r['sonuc'], r['sonuc'])}"
            + (" (karma)" if r["karma"] else "") + (f"  \n**Atıflar:** {s_(r['atif'])}" if s_(r["atif"]) else "")
            + f"\n\n**Kararın başı:**\n\n> {ag.kisisel_veri_maskele(konu)}\n\n**Karar sonu:**\n\n> {ag.kisisel_veri_maskele(son)}"
            + ("\n\n" + ag.karar_madde_md(MEV, df, i) if MEV is not None else "")
            + "\n\n_Kişisel veriler kısmen maskelenmiştir; tam metin için resmî kaynağa başvurun._")

AYM_YOK = ("⚠ **AYM bireysel başvuru verisi yüklenmedi.** Önce veri indirme adımını çalıştırın "
           "(`hf_veri/data/aym_bb` oluşur), sonra demoyu yeniden başlatın.")
AYM_HAK = {"Tümü": None, "Adil yargılanma": "adil_yargilanma", "Makul sürede yargılanma": "makul_sure", "Mülkiyet": "mulkiyet",
           "Kişi hürriyeti / tutukluluk": "kisi_hurriyeti", "Özel hayat / haberleşme": "ozel_hayat", "İfade / basın": "ifade",
           "Kötü muamele": "kotu_muamele", "Yaşam hakkı": "yasam", "Toplantı / örgütlenme": "toplanti", "Eşitlik": "esitlik",
           "Eğitim": "egitim", "Seçme / seçilme": "secme", "Din ve vicdan": "din", "Diğer": "diger"}
ORNEK_AYM = ("Müvekkil hakkında 2014 yılında açılan alacak davası ilk derece, istinaf ve Yargıtay aşamalarıyla birlikte dokuz yıldır "
             "sürmektedir; dosya defalarca bilirkişiye gönderilmiş, duruşmalar uzun aralıklarla ertelenmiştir.")

def aym_ara(olay, hak, k):
    if AYM is None:
        return AYM_YOK, BOS_TABLO, "", []
    if not (olay or "").strip():
        return "Olayı ve hangi hakkın ihlal edildiğini düşündüğünüzü anlatın.", BOS_TABLO, "", []
    iz = ["Yönlendirici → Araştırmacı ajan (AYM bireysel başvuru)"]
    sk = AYM_BM25.skor(lx.tokenize(olay))
    ht = AYM_HAK.get(hak)
    filtre = AYM["hak_turu"].values == ht if ht else np.ones(len(AYM), dtype=bool)
    sk = np.where(filtre, sk, 0.0)
    sira = [int(i) for i in np.argsort(-sk)[:300] if sk[i] > 0]
    sira = sira[:max(int(k), 30)]
    iz.append(f"Araştırmacı: başvuru konusu + olay metinlerinde BM25 araması → {len(sira)} karar" + (f" (hak türü: {hak})" if ht else ""))
    r = am.aym_dagilim(list(AYM["sonuc"].values[sira[:30]]), min_n=MIN_N)
    iz.append(f"Denetçi: dağılım en benzer {min(30, len(sira))} karardan; ihlal oranı yalnızca esasa girilen (ihlal / ihlal yok) kararlardan, asgari {MIN_N}")
    satir = []
    for j, i in enumerate(sira[:int(k)], start=1):
        x = AYM.iloc[i]
        satir.append({"Sıra": j, "Başvuru": f"AYM {x['court']}, B. No: {x['esas_no']}, T. {str(x['karar_tarihi'])[:10]}",
                      "Sonuç": am.SONUC_ADI.get(x["sonuc"], x["sonuc"]), "İhlal edilen hak": ag._kisalt(x["haklar"], 90) or "—",
                      "Konu": ag.kisisel_veri_maskele(ag._kisalt(x["konu"], 240))})
    if not sira:
        return "**Eşleşen karar bulunamadı.** Anlatımı ayrıntılandırın ya da hak filtresini kaldırın.", BOS_TABLO, _iz(iz), []
    return am.dagilim_metni(r, MIN_N, "") + _not("Yöntem notu", am.OLCUM_NOTU), pd.DataFrame(satir), _iz(iz), sira[:int(k)]

def aym_ac(sira, idx_listesi):
    if AYM is None:
        return AYM_YOK
    if not idx_listesi:
        return "Önce bir arama yapın."
    s = int(sira or 1)
    if not 1 <= s <= len(idx_listesi):
        return f"Sıra 1 ile {len(idx_listesi)} arasında olmalı."
    x = AYM.iloc[idx_listesi[s - 1]]
    return (f"### AYM {x['court']} — Başvuru No: {x['esas_no']} ({str(x['karar_tarihi'])[:10]})\n"
            f"**Çıkarılan sonuç:** {am.SONUC_ADI.get(x['sonuc'], x['sonuc'])}" + (f"  \n**İhlal edilen hak(lar):** {x['haklar']}" if x["haklar"] else "")
            + f"\n\n**Başvurunun konusu:**\n\n> {ag.kisisel_veri_maskele(x['konu'])}"
            + f"\n\n**Olaylar (ilk kısım):**\n\n> {ag.kisisel_veri_maskele(ag._kisalt(x['olay'], 1500))}"
            + f"\n\n**Hüküm:**\n\n> {ag.kisisel_veri_maskele(ag._kisalt(x['hukum_ozet'], 1200))}"
            + "\n\n_Kişisel veriler kısmen maskelenmiştir; tam metin için Anayasa Mahkemesi kararlar bilgi bankasına başvurun._")

def mevzuat_ara(sorgu, kanunlar, k):
    if MEV is None:
        return MEV_YOK, BOS_TABLO, "", []
    if not (sorgu or "").strip():
        return "Bir madde (ör. `TBK 344`) ya da konu (ör. `kira bedeli artışı`) yazın.", BOS_TABLO, "", []
    nolar = [KANUN_SECENEK[x] for x in (kanunlar or []) if x in KANUN_SECENEK] or None
    r = ag.mevzuat_ajani(MEV, sorgu, k=int(k), kanunlar=nolar)
    return r["md"], r["tablo"] if len(r["tablo"]) else BOS_TABLO, _iz(r["iz"]), r["idx"]

def madde_ac(sira, idx_listesi):
    if MEV is None:
        return MEV_YOK
    if not idx_listesi:
        return "Önce bir konu araması yapın (doğrudan madde sorgusunda metin zaten yukarıda gösterilir)."
    s = int(sira or 1)
    if not 1 <= s <= len(idx_listesi):
        return f"Sıra 1 ile {len(idx_listesi)} arasında olmalı."
    return ag.madde_md(MEV.satir(idx_listesi[s - 1]), n=4000)

def sozlesme_incele(dosya, metin):
    if dosya:
        metin = ag.belge_oku(dosya if isinstance(dosya, str) else dosya.name)
        if len(metin.strip()) < 50:
            return "Dosyadan metin okunamadı (taranmış PDF olabilir; bu sürümde OCR yok). Metni kutuya yapıştırın.", None, ""
    if not (metin or "").strip():
        return "Sözleşme metnini yapıştırın veya dosya yükleyin.", None, ""
    r = ag.sozlesme_ajani(metin, mev=MEV)
    return r["md"], r["tablo"], _iz(r["iz"])

def taslak_yap(tur, mahkeme, davaci, davali, konu, olay, talepler, k, llm_kullan, anahtar):
    key = (anahtar or "").strip() or API_ANAHTARI if llm_kullan else None
    r = ag.taslak_ajani(ARS, tur, mahkeme, davaci, davali, konu, olay, talepler, k=int(k), api_key=key, model=LLM_MODEL, mev=MEV)
    yol = None
    try:
        import docx
        d = docx.Document()
        for satir in r["taslak"].split("\n"):
            d.add_paragraph(satir)
        yol = os.path.join(tempfile.mkdtemp(), "lexagent_taslak.docx"); d.save(yol)
    except Exception:
        pass
    uyar = r["md"] or ("✓ Taslaktaki tüm esas/karar numaraları geri getirilen gerçek kararlarla"
                       + (", tüm madde atıfları mevzuat tablosuyla doğrulandı." if MEV is not None else " doğrulandı."))
    return r["taslak"], uyar, _iz(r["iz"]), yol

def koordinator(metin):
    rota = ag.yonlendir(metin or "")
    if not (metin or "").strip():
        return "Bir metin girin.", BOS_TABLO, ""
    if rota == "mevzuat":
        if MEV is None:
            return MEV_YOK, BOS_TABLO, _iz(["Koordinatör: girdi MEVZUAT sorusu olarak sınıflandı"])
        r = ag.mevzuat_ajani(MEV, metin, k=10)
        return (r["md"], r["tablo"] if len(r["tablo"]) else BOS_TABLO,
                _iz(["Koordinatör: girdi MEVZUAT sorusu olarak sınıflandı"] + r["iz"]))
    if rota == "sozlesme":
        r = ag.sozlesme_ajani(metin, mev=MEV)
        return r["md"], r["tablo"], _iz(["Koordinatör: girdi SÖZLEŞME olarak sınıflandı"] + r["iz"])
    if rota == "taslak":
        tur = ag.taslak_turu_bul(metin)
        r = ag.taslak_ajani(ARS, tur, "", "", "", metin.strip()[:150], "", "", k=5, mev=MEV)
        return ("```\n" + r["taslak"] + "\n```\n\n" + (r["md"] or ""),
                BOS_TABLO, _iz(["Koordinatör: girdi TASLAK isteği olarak sınıflandı"] + r["iz"]))
    r = ag.arama_ajani(ARS, metin, k=10, mev=MEV, dogrulama_notu="")
    return r["md"] + _not("Yöntem notu", ag.DOGRULAMA_NOTU), r["tablo"], _iz(["Koordinatör: girdi EMSAL ARAMA olarak sınıflandı"] + r["iz"])

emsal_ara = guvenli(emsal_ara); emsal_ara.cikti_sayisi = 4
karar_ac = guvenli(karar_ac)
sozlesme_incele = guvenli(sozlesme_incele); sozlesme_incele.cikti_sayisi = 3
taslak_yap = guvenli(taslak_yap); taslak_yap.cikti_sayisi = 4
koordinator = guvenli(koordinator); koordinator.cikti_sayisi = 3
mevzuat_ara = guvenli(mevzuat_ara); mevzuat_ara.cikti_sayisi = 4
aym_ara = guvenli(aym_ara); aym_ara.cikti_sayisi = 4
aym_ac = guvenli(aym_ac)
madde_ac = guvenli(madde_ac)

# Mevzuat sekmesindeki kanun filtresi: yalnızca tabloda gerçekten bulunan kanunlar
KANUN_SECENEK = {}
if MEV is not None:
    _var = set(MEV.df["kanun_no"].dropna().astype(int))
    for _no in [2709, 6098, 4721, 6102, 6100, 5237, 5271, 2004, 4857, 2577, 6698, 6502, 634, 2918, 5510]:
        if _no in _var:
            KANUN_SECENEK[f"{mz.KISA_AD.get(_no, _no)} ({_no})"] = _no

dag = df["sonuc"].value_counts()
VERI_OZETI = f"""
### Veri
- **{len(df):,} Yargıtay kararı**, {df['court'].nunique()} daire, {int(df['year'].min())}–{int(df['year'].max())} yılları. Kaynak: Hugging Face `{REPO}` (kamuya açık karar metinleri).
- Arama: BM25 (anahtar sözcük + kanun maddesi) + anlamsal gömme (`{MODEL_ADI}`), RRF ile birleştirme.
- Sonuç etiketi kural tabanlı çıkarıcıyla üretildi (lexagent_core {lx.SURUM}): {', '.join(f"{ag.SONUC_ADI.get(k, k)} {v}" for k, v in dag.head(6).items())}.
- Mevzuat: {f"{MEV.df['kanun_no'].nunique()} kanun, {len(MEV.df):,} madde. Kaynak: Hugging Face `hasankursun/turkish-legislation-corpus` (mevzuat.gov.tr kaynaklı, **CC-BY-4.0**). Resmî metin değildir; güncellik mevzuat.gov.tr'den kontrol edilmelidir." if MEV is not None else "yüklenmedi (mevzuat özellikleri kapalı)."}
- AYM bireysel başvuru: {f"{len(AYM):,} karar; sonuç hüküm bölümünden kural tabanlı çıkarıldı ({', '.join(f'{am.SONUC_ADI.get(k, k)} {v}' for k, v in AYM['sonuc'].value_counts().head(5).items())}). Arama yalnızca başvuru konusu + olay metninde yapılır (değerlendirme/hüküm metni aramaya girmez)." if AYM is not None else "yüklenmedi (sekme kapalı)."}
- Modüller: lexagent_core {lx.SURUM}, lexagent_agents {ag.AGENTS_SURUM}, lexagent_mevzuat {mz.MEVZUAT_SURUM}, lexagent_aym {am.AYM_SURUM}.

### Sınırlar
1. **Sonuç dağılımı bir tahmin değildir.** Benzer kararlarda görülen sonuçların sayımıdır; {MIN_N}'den az esasa ilişkin emsal varsa hiç gösterilmez.
2. **Ön ölçüm:** Yargıtay kararları olay anlatımı içermediği için kısa olay anlatımından dağılımın ayırt ediciliği sınırlı (AUC≈0,60). Olay anlatımı içeren ilk derece (UYAP) kararlarıyla geliştirme sürüyor.
3. Sonuç çıkarıcı etiketleri henüz bir hukukçu tarafından örneklem üzerinde doğrulanmadı.
4. Sözleşme taraması **ön tarama**dır: ifadeleri işaretler; kanuna aykırılık tespiti yapmaz. Gösterilen kanun maddeleri kural tabanlı
   "ilgili olabilecek" eşleştirmelerdir; metinleri tablodan gelir, beklenen ifade metinde yoksa eşleştirme hiç gösterilmez. Taranmış PDF için OCR yok.
5. Taslaklar iskelettir; emsal künyeleri yalnızca gerçekten bulunan kararlardan, HUKUKİ NEDENLER yalnızca mevzuat tablosunda doğrulanan
   maddelerden gelir. Kanun maddesi uydurulmaz; doğrulanamayan her numara ve madde atfı işaretlenir.
6. Mevzuat metni **bugünkü** (yürürlükteki) hâlidir; eski tarihli bir kararın atıf yaptığı maddenin o tarihteki metni farklı olabilir.
   Mülga kanunlar (ör. 818 sayılı BK, 743 sayılı MK) tabloda yoktur ve "mülga" olarak işaretlenir.
7. Kişisel veriler **kısmen** maskelenir; tam anonimleştirme garantisi yoktur. AYM kararlarında başvurucu adları kaynakta maskesizdir;
   demo alıntılarda adları maskelemeye çalışır, ancak her adı yakalayamayabilir.
8. AYM sekmesindeki dağılım bir tahmin değildir; ayırt edicilik ölçümü (bir-dışarıda, AUC) "Ön ölçüm" notunda verilir.
"""

SITE_CSS = """
<style>
.gradio-container {max-width: 1180px !important; margin: 0 auto !important;
  --color-accent: #1F3A5F; --color-accent-soft: #e8eef7; --slider-color: #1F3A5F;
  --button-primary-background-fill: #1F3A5F; --button-primary-background-fill-hover: #2b4f80; --button-primary-border-color: #1F3A5F;
  --checkbox-background-color-selected: #1F3A5F; --loader-color: #1F3A5F;}
input[type=range] {accent-color: #1F3A5F;}
button[role=tab][aria-selected=true] {color: #1F3A5F !important; border-color: #1F3A5F !important;}
button[role=tab][aria-selected=true]::after {background: #1F3A5F !important;}
footer {display: none !important;}
#lx-ust {display: flex; align-items: center; gap: 12px; padding: 14px 2px 10px; border-bottom: 1px solid var(--border-color-primary); margin-bottom: 4px;}
#lx-ust .marka {font-size: 22px; font-weight: 700; letter-spacing: .2px; color: var(--body-text-color);}
#lx-ust .alt {color: var(--body-text-color-subdued); font-size: 14px;}
#lx-ust .rozet {margin-left: auto; font-size: 11px; font-weight: 600; padding: 3px 10px; border-radius: 999px;
                background: #FFF2CC; color: #6b4e00; border: 1px solid #f1d98a;}
#lx-alt {font-size: 12px; line-height: 1.5; color: var(--body-text-color-subdued); border-top: 1px solid var(--border-color-primary);
         margin-top: 22px; padding-top: 10px;}
button.primary {background: #1F3A5F !important; border-color: #1F3A5F !important; color: #fff !important;}
button.primary:hover {background: #2b4f80 !important;}
details summary {cursor: pointer; color: var(--body-text-color-subdued); font-size: 13px;}
</style>
"""
SITE_UST = ('<div id="lx-ust"><span class="marka">EmsalAI</span>'
            '<span class="alt">Hukuki araştırma ve ön değerlendirme</span><span class="rozet">TASLAK</span></div>')
SITE_ALT = ('<div id="lx-alt">' + ag.UYARI_METNI + '<br>Kararlar: mrfg/turkish-court-decisions (CC0). '
            'Mevzuat: hasankursun/turkish-legislation-corpus (CC-BY-4.0, mevzuat.gov.tr kaynaklı; resmî metin değildir).</div>')

def _goster():
    return gr.update(visible=True)

def _ayrinti():
    with gr.Accordion("İşlem ayrıntıları", open=False):
        return gr.Markdown()

with gr.Blocks(title="EmsalAI") as demo:
    gr.HTML(SITE_CSS + SITE_UST)
    with gr.Tab("Genel arama"):
        k_in = gr.Textbox(lines=6, label="Sorunuz", placeholder="Olay anlatımı, madde (ör. TBK 344), sözleşme metni ya da “ihtarname taslağı hazırla …”")
        k_btn = gr.Button("Ara", variant="primary")
        k_md = gr.Markdown()
        with gr.Column(visible=False) as k_sonuc:
            k_tab = gr.Dataframe(wrap=True); k_iz = _ayrinti()
        k_btn.click(koordinator, [k_in], [k_md, k_tab, k_iz]).then(_goster, None, k_sonuc)
    with gr.Tab("Emsal kararlar"):
        with gr.Row():
            with gr.Column(scale=3):
                e_olay = gr.Textbox(lines=6, label="Olay", placeholder="Olayı kısaca anlatın")
            with gr.Column(scale=2):
                e_daire = gr.Dropdown(DAIRE_LISTESI, multiselect=True, label="Daire")
                e_yil = gr.Number(label="En erken yıl", value=None, precision=0)
                e_k = gr.Slider(3, 30, value=10, step=1, label="Sonuç sayısı")
        e_btn = gr.Button("Ara", variant="primary")
        e_md = gr.Markdown()
        e_idx = gr.State([])
        with gr.Column(visible=False) as e_sonuc:
            e_tab = gr.Dataframe(wrap=True)
            with gr.Row():
                e_sira = gr.Number(label="Sıra no", value=1, precision=0)
                e_ac = gr.Button("Kararı aç")
            e_detay = gr.Markdown(); e_iz = _ayrinti()
        e_btn.click(emsal_ara, [e_olay, e_daire, e_yil, e_k], [e_md, e_tab, e_iz, e_idx]).then(_goster, None, e_sonuc)
        e_ac.click(karar_ac, [e_sira, e_idx], [e_detay])
    with gr.Tab("AYM başvuruları"):
        with gr.Row():
            with gr.Column(scale=3):
                a_olay = gr.Textbox(lines=6, label="Olay ve iddia edilen hak ihlali", placeholder="Olayı ve hangi hakkınızın ihlal edildiğini düşündüğünüzü anlatın")
            with gr.Column(scale=2):
                a_hak = gr.Dropdown(list(AYM_HAK), value="Tümü", label="Hak türü")
                a_k = gr.Slider(3, 30, value=10, step=1, label="Sonuç sayısı")
        a_btn = gr.Button("Ara", variant="primary")
        a_md = gr.Markdown()
        a_idx = gr.State([])
        with gr.Column(visible=False) as a_sonuc:
            a_tab = gr.Dataframe(wrap=True)
            with gr.Row():
                a_sira = gr.Number(label="Sıra no", value=1, precision=0)
                a_ac = gr.Button("Kararı aç")
            a_detay = gr.Markdown(); a_iz = _ayrinti()
        a_btn.click(aym_ara, [a_olay, a_hak, a_k], [a_md, a_tab, a_iz, a_idx]).then(_goster, None, a_sonuc)
        a_ac.click(aym_ac, [a_sira, a_idx], [a_detay])
    with gr.Tab("Mevzuat"):
        with gr.Row():
            with gr.Column(scale=3):
                m_q = gr.Textbox(label="Madde ya da konu", placeholder="TBK 344 · TMK m. 166 · kira bedeli artış oranı")
            with gr.Column(scale=2):
                m_kanun = gr.Dropdown(list(KANUN_SECENEK), multiselect=True, label="Kanun")
                m_k = gr.Slider(3, 30, value=10, step=1, label="Sonuç sayısı")
        m_btn = gr.Button("Ara", variant="primary")
        m_md = gr.Markdown()
        m_idx = gr.State([])
        with gr.Column(visible=False) as m_sonuc:
            m_tab = gr.Dataframe(wrap=True)
            with gr.Row():
                m_sira = gr.Number(label="Sıra no", value=1, precision=0)
                m_ac = gr.Button("Maddeyi aç")
            m_detay = gr.Markdown(); m_iz = _ayrinti()
        m_btn.click(mevzuat_ara, [m_q, m_kanun, m_k], [m_md, m_tab, m_iz, m_idx]).then(_goster, None, m_sonuc)
        m_ac.click(madde_ac, [m_sira, m_idx], [m_detay])
    with gr.Tab("Sözleşme tarama"):
        with gr.Row():
            s_dosya = gr.File(label="Sözleşme dosyası (.txt, .docx, .pdf)", file_types=[".txt", ".docx", ".pdf"], type="filepath")
            s_metin = gr.Textbox(lines=12, label="ya da metin", placeholder="Sözleşme metnini buraya yapıştırın")
        s_btn = gr.Button("Tara", variant="primary")
        s_md = gr.Markdown()
        with gr.Column(visible=False) as s_sonuc:
            s_tab = gr.Dataframe(wrap=True); s_iz = _ayrinti()
        s_btn.click(sozlesme_incele, [s_dosya, s_metin], [s_md, s_tab, s_iz]).then(_goster, None, s_sonuc)
    with gr.Tab("Dilekçe taslağı"):
        with gr.Row():
            t_tur = gr.Dropdown(["dava dilekçesi", "cevap dilekçesi", "ihtarname", "hukuki mütalaa"], value="dava dilekçesi", label="Belge türü")
            t_mah = gr.Textbox(label="Mahkeme", placeholder="ör. İstanbul 5. İş Mahkemesi")
            t_k = gr.Slider(0, 10, value=5, step=1, label="Emsal sayısı")
        with gr.Row():
            t_dc = gr.Textbox(label="Davacı / Keşideci")
            t_dl = gr.Textbox(label="Davalı / Muhatap")
        t_konu = gr.Textbox(label="Konu")
        t_olay = gr.Textbox(lines=5, label="Olaylar")
        t_talep = gr.Textbox(lines=3, label="Talepler")
        with gr.Accordion("Dil iyileştirme (isteğe bağlı)", open=False):
            t_llm = gr.Checkbox(label="LLM kullan (atıflar yine denetlenir)", value=False)
            t_key = gr.Textbox(label="Anthropic API anahtarı", type="password")
        t_btn = gr.Button("Taslak oluştur", variant="primary")
        with gr.Column(visible=False) as t_sonuc:
            t_out = gr.Textbox(lines=22, label="Taslak")
            t_uyar = gr.Markdown(); t_dosya = gr.File(label="Word dosyası"); t_iz = _ayrinti()
        t_btn.click(taslak_yap, [t_tur, t_mah, t_dc, t_dl, t_konu, t_olay, t_talep, t_k, t_llm, t_key], [t_out, t_uyar, t_iz, t_dosya]).then(_goster, None, t_sonuc)
    with gr.Tab("Hakkında"):
        gr.Markdown(VERI_OZETI)
    gr.HTML(SITE_ALT)

print("Arayüz hazır.")
''')

code('''
# Demo bağlantısı aşağıda çıkar. Durdurmak için hücreyi durdur (■). Bağlantı oturum kapanınca da sona erer.
demo.launch(share=PAYLAS, debug=False)
''')

md("""
### Kullanım
Bağlantı açıldıktan sonra sekmeler: Genel arama · Emsal kararlar · AYM başvuruları · Mevzuat · Sözleşme tarama · Dilekçe taslağı · Hakkında.
Sorun çıkarsa: hücreyi durdurup son iki hücreyi yeniden çalıştır. Veri, tablo ve gömmeler önbellekte olduğundan ikinci açılış hızlıdır.
""")

nb = {"cells": cells, "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                                   "language_info": {"name": "python"}, "accelerator": "GPU", "colab": {"provenance": []}},
      "nbformat": 4, "nbformat_minor": 0}
json.dump(nb, open(CIKTI, "w"), ensure_ascii=False, indent=1)
print("yazıldı:", CIKTI, len(cells), "hücre")
