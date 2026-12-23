"""AYM serbest anlatım ölçümü (v1): kullanıcının doldurduğu şablonu cevap anahtarıyla puanlar.
Kullanım: python3 aym_serbest_olcum_v1.py <doldurulmuş şablon.xlsx> <anahtar.csv> <aym_bb parquet>
Her anlatım için: BM25 ile en benzer 30 esas kararı (kaynak karar, aynı başvuru no ve aynı gün+bölüm HARİÇ) -> ihlal oranı.
Ölçüler: AUC (ihlal / ihlal yok) + %95 bootstrap aralığı; karşılaştırma: aynı kararların resmî konu metniyle arama."""
import sys, os, random, re
import numpy as np, pandas as pd
from openpyxl import load_workbook
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))   # backend modülleri
import lexagent_core as lx, lexagent_aym as am

SABLON, ANAHTAR, AYM_YOL = sys.argv[1:4]
K, MIN_N = 30, 5

w = load_workbook(SABLON)["Anlatımlar"]
# anlatım sütunu başlığından bulunur (v1: D, v2: E)
SUTUN = next(j for j in range(1, w.max_column + 1) if str(w.cell(1, j).value or "").startswith("Sizin anlatımınız"))
girdi = {}
for r in range(2, w.max_row + 1):
    kod, metin = w.cell(r, 2).value, w.cell(r, SUTUN).value
    m = str(metin or "").strip()
    # atlama notları anlatım sayılmaz ('bunu boş bıraktım', 'geçiyorum', 'atladım')
    if kod and m and len(m) >= 25 and not re.search(r"boş\s*bırak|geçiyorum|atlad|^-+$", m, re.I):
        girdi[str(kod)] = m
    elif kod and m:
        print(f"  atlandı ({kod}): {m[:40]!r}")
anahtar = pd.read_csv(ANAHTAR).set_index("kod")
print(f"Doldurulan: {len(girdi)} / {len(anahtar)}")
if len(girdi) < 10:
    sys.exit("En az 10 doldurulmuş satır gerekli.")

d = am.aym_isle_parquet(AYM_YOL).reset_index(drop=True)
bm = lx.BM25(am.aym_belge_tokenlari(d))
id_sira = {v: i for i, v in enumerate(d["id"].astype(str))}
esas_no = d["esas_no"].astype(str).to_numpy()
gun = (d["court"].astype(str) + "|" + d["karar_tarihi"].astype(str)).to_numpy()
sonuc = d["sonuc"].to_numpy()
esas_mi = np.isin(sonuc, ["IHLAL", "IHLAL_YOK"])

def oran(sorgu, i):
    s = bm.skor(lx.tokenize(sorgu))
    s[(esas_no == esas_no[i]) | (gun == gun[i])] = 0
    s[i] = 0
    kom = [j for j in np.argsort(-s)[:K * 4] if s[j] > 0 and esas_mi[j]][:K]
    return (np.mean(sonuc[kom] == "IHLAL"), len(kom)) if len(kom) >= MIN_N else (np.nan, len(kom))

def bootstrap(P, Y, n=2000, tohum=1):
    rnd = np.random.default_rng(tohum); v = []
    for _ in range(n):
        j = rnd.integers(0, len(Y), len(Y))
        a = lx.auc(P[j], Y[j])
        if a is not None:
            v.append(a)
    return np.percentile(v, [2.5, 97.5])

satir = []
for kod, metin in girdi.items():
    i = id_sira.get(str(anahtar.at[kod, "id"]))
    if i is None:
        print("⚠ anahtarda olup veride olmayan karar:", kod); continue
    p_k, n_k = oran(metin, i)
    p_r, _ = oran(d["konu"].iat[i], i)
    satir.append({"kod": kod, "y": int(anahtar.at[kod, "sonuc"] == "IHLAL"), "p_kullanici": p_k, "n": n_k, "p_resmi": p_r,
                  "uzunluk": len(metin)})
t = pd.DataFrame(satir)
Y = t["y"].to_numpy()
for ad, sut in (("Kullanıcı anlatımı", "p_kullanici"), ("Resmî konu metni (karşılaştırma)", "p_resmi")):
    m = ~t[sut].isna().to_numpy()
    P = t[sut].to_numpy()[m]; y = Y[m]
    a = lx.auc(P, y); lo, hi = bootstrap(P, y)
    print(f"{ad:34s}: AUC {a:.3f}  (%95 aralık {lo:.2f}–{hi:.2f}, n={m.sum()}; ihlal {int(y.sum())} / ihlal yok {int(len(y) - y.sum())})")
print(f"Anlatım uzunluğu medyan: {int(t['uzunluk'].median())} karakter | yetersiz komşu (atlanan): {int(t['p_kullanici'].isna().sum())}")
print("Not: 0,5 = bilgi yok. 50 örnekte aralık geniştir; tek bir sayı değil aralık yorumlanmalıdır.")
