"""Anlamsal (gömme) arama ölçümü (v1): mevzuat hit@k ve AYM bir-dışarıda AUC; BM25 / anlamsal / karma (RRF) karşılaştırması.
Kullanım: python3 anlamsal_olcum_v1.py <veri_klasörü> [örnek=3000]   (gommeler_uret_v1.py çıktıları aynı klasörde olmalı)"""
import sys, os, time, random
import numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))   # backend modülleri
import lexagent_core as lx, lexagent_mevzuat as mz, lexagent_aym as am, gommeler_uret_v1 as gu   # gommeler_uret_v1 depo kökünde
from sentence_transformers import SentenceTransformer

VERI = sys.argv[1]; N = int(sys.argv[2]) if len(sys.argv) > 2 else 3000
model = SentenceTransformer(gu.MODEL, device="cpu"); model.max_seq_length = gu.UZUNLUK
enc = lambda L: model.encode(["query: " + q for q in L], batch_size=64, normalize_embeddings=True, convert_to_numpy=True).astype(np.float32)

def rrf_sira(skorlar, agirlik, k=60, havuz=300):
    """skorlar: [np.array]; her listeden ilk 'havuz' sıra; ağırlıklı RRF. Döner: sıralı indeksler."""
    toplam = {}
    for s, w in zip(skorlar, agirlik):
        for r, i in enumerate(np.argsort(-s)[:havuz]):
            if s[i] > 0 or w == 0:
                toplam[i] = toplam.get(i, 0) + w / (k + r + 1)
    return [i for i, _ in sorted(toplam.items(), key=lambda x: -x[1])]

# ------------------------------------------------ mevzuat
A = mz.MevzuatArsivi(mz.maddeler_tablosu(pd.read_parquet(os.path.join(VERI, "mevzuat", "kanunlar_v1.parquet"), columns=["text", "url"])))
E = np.load(os.path.join(VERI, f"mevzuat_emb_{gu.mevzuat_anahtar(A.df)}.npy")).astype(np.float32)
maske = A._ara_maske.to_numpy()
S = [("kira bedelinin tespiti", [(6098, "344"), (6098, "345")]), ("kira bedeli artış oranı tüketici fiyat endeksi", [(6098, "344")]),
     ("kıdem tazminatı", [(1475, "14"), (4857, "120")]), ("ceza koşulu indirim", [(6098, "182"), (6102, "22")]),
     ("kişisel verilerin işlenme şartları", [(6698, "5")]), ("işçinin haklı nedenle derhal fesih hakkı", [(4857, "24")]),
     ("boşanma sebepleri zina", [(4721, "161")]), ("haksız fiil sorumluluğu", [(6098, "49")]), ("kira sözleşmesinin tanımı", [(6098, "299")]),
     ("temerrüt faizi oranı", [(6098, "120"), (3095, "2")]), ("ihtiyati tedbir şartları", [(6100, "389")]), ("tutuklama nedenleri", [(5271, "100")]),
     ("taksirle öldürme", [(5237, "85")]), ("itirazın iptali davası", [(2004, "67")]), ("yetki sözleşmesi", [(6100, "17")]),
     ("mesafeli sözleşmelerde cayma hakkı", [(6502, "48")]), ("kasten öldürme", [(5237, "81")]), ("ihbar süreleri iş sözleşmesinin feshi", [(4857, "17")]),
     ("vekaletname ile temsil yetkisi", [(6098, "40"), (6098, "502")]), ("zamanaşımı süresi on yıl", [(6098, "146")]),
     # bilinen soruların ikinci grubu (yeni, ayarlamada kullanılmadı): aşırı uyumu denetlemek için
     ("işyerinde mobbing psikolojik taciz", [(6098, "417")]), ("evlilik birliğinin temelden sarsılması", [(4721, "166")]),
     ("nafaka yoksulluk", [(4721, "175")]), ("hırsızlık suçu", [(5237, "141")]), ("dolandırıcılık", [(5237, "157")]),
     ("ayıplı mal satıcının sorumluluğu", [(6098, "219"), (6502, "8"), (6502, "11")]), ("eser sözleşmesi tanımı", [(6098, "470")]),
     ("kat malikleri kurulu", [(634, "27"), (634, "28")]), ("trafik kazası işletenin sorumluluğu", [(2918, "85")]), ("velayet", [(4721, "335")]),
     ("mirasçılıktan çıkarma", [(4721, "510")]), ("sebepsiz zenginleşme", [(6098, "77")]), ("istinaf süresi", [(6100, "345")]),
     ("ifade özgürlüğü", [(2709, "26")]), ("mülkiyet hakkı anayasa", [(2709, "35")])]
ky = A.df["kanun_no"].to_numpy(); mn = A.df["madde_no"].to_numpy()
def hit(sira, bek):
    for j, i in enumerate(sira[:10]):
        if (ky[i] if ky[i] is not pd.NA else None, mn[i]) in bek:
            return j
    return None
Q = enc([q for q, _ in S])
sonuc = {}
for ad, fn in {
    "BM25 (v1.2)": lambda q, v: [i for i, _ in A.ara(q, k=10)],
    "anlamsal": lambda q, v: list(np.argsort(-np.where(maske, (E @ v) * A._carp, -9))[:10]),
    "karma RRF 1:1": lambda q, v: rrf_sira([A.bm25.skor(lx.tokenize(q)) * A._carp, np.where(maske, (E @ v) * A._carp, 0)], [1, 1]),
    "karma RRF BM25 2:1": lambda q, v: rrf_sira([A.bm25.skor(lx.tokenize(q)) * A._carp, np.where(maske, (E @ v) * A._carp, 0)], [2, 1]),
    "karma RRF 1:2": lambda q, v: rrf_sira([A.bm25.skor(lx.tokenize(q)) * A._carp, np.where(maske, (E @ v) * A._carp, 0)], [1, 2]),
}.items():
    for grup, aralik in (("eski 20", range(0, 20)), ("yeni 15", range(20, len(S)))):
        r = [hit(fn(S[j][0], Q[j]), S[j][1]) for j in aralik]
        n = len(r)
        print(f"MEVZUAT {ad:20s} {grup}: hit@1 {sum(x == 0 for x in r)}/{n}  hit@3 {sum(x is not None and x < 3 for x in r)}/{n}  hit@10 {sum(x is not None for x in r)}/{n}")
for j in (7, 18, 19):
    q = S[j][0]; v = Q[j]
    print(f"   '{q}': anlamsal ilk 3 = {[mz.kisa_kunye(ky[i], mn[i]) for i in np.argsort(-np.where(maske, (E @ v) * A._carp, -9))[:3]]}")

# ------------------------------------------------ AYM
ham = sorted(os.path.join(r, f) for r, _, fs in os.walk(os.path.join(VERI, "hf_veri", "data", "aym_bb")) for f in fs if f.endswith(".parquet"))
d = am.aym_isle_parquet(ham).reset_index(drop=True)
EA = np.load(os.path.join(VERI, f"aym_emb_{gu.aym_anahtar(d)}.npy")).astype(np.float32)
bm = lx.BM25(am.aym_belge_tokenlari(d))
sonuc_ = d["sonuc"].to_numpy(); esas_no = d["esas_no"].astype(str).to_numpy()
gun = (d["court"].astype(str) + "|" + d["karar_tarihi"].astype(str)).to_numpy()
HED = {"esas": (lambda s: s in ("IHLAL", "IHLAL_YOK")), "başvuru": (lambda s: s in ("IHLAL", "IHLAL_YOK", "KABUL_EDILEMEZ"))}
for hedef, uygun in HED.items():
    ad = [i for i in range(len(d)) if uygun(sonuc_[i]) and d["konu"].iat[i] and d["olay"].iat[i]]
    random.Random(42).shuffle(ad); ad = ad[:N]
    for sorgu in ("konu", "olay"):
        qs = [d["konu"].iat[i] if sorgu == "konu" else d["olay"].iat[i][:600] for i in ad]
        QV = enc(qs)
        sonuc_k = {"BM25": [], "anlamsal": [], "karma RRF 1:1": []}; Y = []
        for qi, i in enumerate(ad):
            b = bm.skor(lx.tokenize(qs[qi])); a = EA @ QV[qi]
            har = (esas_no == esas_no[i]) | (gun == gun[i])
            b[har] = 0; a[har] = -9
            Y.append(int(sonuc_[i] == "IHLAL"))
            for ad_, sira in (("BM25", [j for j in np.argsort(-b)[:120] if b[j] > 0]), ("anlamsal", list(np.argsort(-a)[:120])),
                              ("karma RRF 1:1", rrf_sira([b, np.where(har, 0, a + 1)], [1, 1], havuz=120))):
                kom = [j for j in sira if uygun(sonuc_[j])][:30]
                sonuc_k[ad_].append(np.mean([sonuc_[j] == "IHLAL" for j in kom]) if len(kom) >= 5 else np.nan)
        Y = np.array(Y)
        for ad_, P in sonuc_k.items():
            P = np.array(P); m = ~np.isnan(P)
            print(f"AYM {hedef:8s} sorgu={sorgu:5s} {ad_:14s} AUC {lx.auc(P[m], Y[m]):.3f}  Brier {np.mean((P[m] - Y[m]) ** 2):.4f}  (n={m.sum()})")
print("BİTTİ")
