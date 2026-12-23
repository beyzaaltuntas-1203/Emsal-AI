"""AYM bireysel başvuru: olay/konu anlatımından sonuç dağılımı ne kadar ayırt edici? (bir-dışarıda değerlendirme, v1)
Kullanım: python3 aym_olcum_v1.py <aym_bb parquet> [örnek_sayısı=4000]   (AYM_ANA=0: yalnızca biçim denetimi; AYM_BICIM=0: biçim denetimi yok)
Çıktı: her senaryo için AUC (komşu dağılımı), taban çizgileri (hak türü, yıl) ve Brier.
Hiçbir dosya yazmaz. Bellek: yalnızca gerekli sütunlar; metin işlendikten sonra bırakılır."""
import sys, os, time, random
from collections import defaultdict, Counter
import numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))   # backend modülleri
import lexagent_core as lx, lexagent_aym as am

YOL = sys.argv[1]
N_ORNEK = int(sys.argv[2]) if len(sys.argv) > 2 else 4000
K, MIN_N = 30, 5

t0 = time.time()
d = pd.read_parquet(YOL, columns=["esas_no", "court", "karar_tarihi", "year", "text"])
R = d["text"].map(am.aym_sonuc_cikar)
d["sonuc"] = R.map(lambda r: r["sonuc"])
d["olay"] = d["text"].map(am.olay_metni)
d["konu"] = d["text"].map(am.konu_metni)
d = d.drop(columns=["text"]).reset_index(drop=True)
d["hak_turu"] = d["konu"].map(am.hak_turu)
print(f"Karar: {len(d)} ({time.time()-t0:.0f} sn) | sonuç: {d['sonuc'].value_counts().to_dict()}")

# belge temsili: konu + olayın ilk 1800 karakteri (değerlendirme/hüküm ASLA yok)
belge = [lx.tokenize(f"{k} {o[:1800]}") for k, o in zip(d["konu"], d["olay"])]
bm = lx.BM25(belge)
esas_no = d["esas_no"].astype(str).values
grup_gun = (d["court"].astype(str) + "|" + d["karar_tarihi"].astype(str)).values
sonuc = d["sonuc"].values

HEDEFLER = {
    "esas (ihlal / ihlal yok)": (lambda s: s in ("IHLAL", "IHLAL_YOK"), lambda s: s == "IHLAL"),
    "başvuru (ihlal / ihlal yok + kabul edilemez)": (lambda s: s in ("IHLAL", "IHLAL_YOK", "KABUL_EDILEMEZ"), lambda s: s == "IHLAL"),
}

def grup_orani(alan, uygun, pozitif):
    say = defaultdict(lambda: [0, 0])
    for g, s in zip(d[alan].values, sonuc):
        if uygun(s):
            say[g][0] += pozitif(s); say[g][1] += 1
    return say

def olc(ad_hedef, sorgu_turu, siki):
    uygun, pozitif = HEDEFLER[ad_hedef]
    adaylar = [i for i in range(len(d)) if uygun(sonuc[i]) and d["konu"].iat[i] and d["olay"].iat[i]]
    random.Random(42).shuffle(adaylar)
    adaylar = adaylar[:N_ORNEK]
    pbar = np.mean([pozitif(s) for s in sonuc if uygun(s)])
    gr = {a: grup_orani(a, uygun, pozitif) for a in ("hak_turu", "year")}
    P, Y, PH, PY = [], [], [], []
    atlanan = 0
    for i in adaylar:
        q = d["konu"].iat[i] if sorgu_turu == "konu" else d["olay"].iat[i][:600]
        s = bm.skor(lx.tokenize(q))
        haric = np.where(esas_no == esas_no[i])[0]
        s[haric] = -1
        if siki:
            s[np.where(grup_gun == grup_gun[i])[0]] = -1
        kom = [j for j in np.argsort(-s)[:K * 3] if s[j] > 0 and uygun(sonuc[j])][:K]
        if len(kom) < MIN_N:
            atlanan += 1; continue
        y = int(pozitif(sonuc[i]))
        P.append(np.mean([pozitif(sonuc[j]) for j in kom])); Y.append(y)
        # taban çizgileri: kendi kararı hariç grup oranı
        for alan, hedef in (("hak_turu", PH), ("year", PY)):
            a, b = gr[alan][d[alan].iat[i]]
            hedef.append((a - y) / (b - 1) if b > 1 else pbar)
    P, Y = np.array(P), np.array(Y)
    print(f"\n## {ad_hedef} | sorgu: {sorgu_turu} | {'SIKI (aynı gün+bölüm hariç)' if siki else 'standart'}")
    print(f"   değerlendirilen {len(Y)} (atlanan {atlanan}) | pozitif oranı {Y.mean():.2f}")
    print(f"   AUC komşu dağılımı : {lx.auc(P, Y):.3f}")
    print(f"   AUC hak türü tabanı: {lx.auc(PH, Y):.3f}   | AUC yıl tabanı: {lx.auc(PY, Y):.3f}")
    print(f"   Brier komşu {np.mean((P - Y) ** 2):.4f} | hak türü {np.mean((np.array(PH) - Y) ** 2):.4f} | sabit oran {np.mean((pbar - Y) ** 2):.4f}")
    return lx.auc(P, Y), lx.auc(PH, Y)

if os.environ.get("AYM_ANA", "1") == "1":        # AYM_ANA=0: yalnızca biçim denetimi
    for hedef in HEDEFLER:
        for sorgu_turu in ("konu", "olay"):
            for siki in (False, True):
                olc(hedef, sorgu_turu, siki)

# ---- biçim etkisi denetimi: kısa biçimli (BAŞVURUNUN ÖZETİ) kararlar aramadan ÇIKARILINCA ayırt edicilik ne kalıyor?
# Kısa biçim AYM'nin yerleşik içtihat uyguladığı başvurularda kullanılır; kullanıcının anlatımında bu biçim bilgisi olmaz.
if os.environ.get("AYM_BICIM", "1") == "1":
    d2 = pd.read_parquet(YOL, columns=["text"])["text"].map(lambda t: bool(am._OLAY.search(t))).values
    print(f"\n# Biçim: klasik (OLAY VE OLGULAR) {d2.sum()} | kısa biçim (ÖZET) {len(d2) - d2.sum()}")
    print("  ihlal oranı (esas): klasik", round(float(np.mean([s == "IHLAL" for s, k in zip(sonuc, d2) if k and s in ("IHLAL", "IHLAL_YOK")])), 3),
          "| kısa", round(float(np.mean([s == "IHLAL" for s, k in zip(sonuc, d2) if not k and s in ("IHLAL", "IHLAL_YOK")])), 3))
    sonuc_tam = sonuc.copy()
    sonuc = np.where(d2, sonuc_tam, "BICIM_DISI")          # kısa biçimliler ne sorgu ne komşu olur
    for hedef in HEDEFLER:
        for sorgu_turu in ("konu", "olay"):
            olc(hedef, sorgu_turu, True)
    sonuc = sonuc_tam
print(f"\nToplam süre: {(time.time()-t0)/60:.1f} dk")
