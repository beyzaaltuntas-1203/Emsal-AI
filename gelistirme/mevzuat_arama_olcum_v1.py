# Mevzuat araması ölçümü: bilinen sorular -> beklenen madde(ler); hit@1/3/10
import os, sys, numpy as np, pandas as pd
sys.path.insert(0, os.path.join(sys.argv[1], "backend"))
sys.path.insert(0, sys.argv[1])
import lexagent_core as lx, lexagent_mevzuat as mz
M = pd.read_parquet(sys.argv[2])
S = [("kira bedelinin tespiti", [(6098, "344"), (6098, "345")]),
     ("kira bedeli artış oranı tüketici fiyat endeksi", [(6098, "344")]),
     ("kıdem tazminatı", [(1475, "14"), (4857, "120")]),
     ("ceza koşulu indirim", [(6098, "182"), (6102, "22")]),
     ("kişisel verilerin işlenme şartları", [(6698, "5")]),
     ("işçinin haklı nedenle derhal fesih hakkı", [(4857, "24")]),
     ("boşanma sebepleri zina", [(4721, "161")]),
     ("haksız fiil sorumluluğu", [(6098, "49")]),
     ("kira sözleşmesinin tanımı", [(6098, "299")]),
     ("temerrüt faizi oranı", [(6098, "120"), (3095, "2")]),
     ("ihtiyati tedbir şartları", [(6100, "389")]),
     ("tutuklama nedenleri", [(5271, "100")]),
     ("taksirle öldürme", [(5237, "85")]),
     ("itirazın iptali davası", [(2004, "67")]),
     ("yetki sözleşmesi", [(6100, "17")]),
     ("mesafeli sözleşmelerde cayma hakkı", [(6502, "48")]),
     ("kasten öldürme", [(5237, "81")]),
     ("ihbar süreleri iş sözleşmesinin feshi", [(4857, "17")]),
     ("vekaletname ile temsil yetkisi", [(6098, "40"), (6098, "502")]),
     ("zamanaşımı süresi on yıl", [(6098, "146")])]
def olc(A, ad):
    h1 = h3 = h10 = 0; sat = []
    for q, bek in S:
        r = [(int(A.df["kanun_no"].iat[i]) if A.df["kanun_no"].iat[i] == A.df["kanun_no"].iat[i] else None, A.df["madde_no"].iat[i]) for i, _ in A.ara(q, k=10)]
        rank = next((j for j, x in enumerate(r) if x in bek), None)
        h1 += rank == 0; h3 += rank is not None and rank < 3; h10 += rank is not None
        sat.append(f"{q[:30]:30s} -> {rank} | ilk: {mz.kisa_kunye(*r[0]) if r and r[0][0] else '-'}")
    print(f"{ad}: hit@1 {h1}/{len(S)}  hit@3 {h3}/{len(S)}  hit@10 {h10}/{len(S)}")
    return sat
A = mz.MevzuatArsivi(M)
for s in olc(A, sys.argv[3] if len(sys.argv) > 3 else "mevcut"): print("   ", s)

# ---- varyantlar
def varyant(baslik_kat, ad_kat, temel_onc, gecici_ceza, ad):
    A2 = mz.MevzuatArsivi.__new__(mz.MevzuatArsivi); A2.__dict__.update(A.__dict__)
    d = A.df
    tok = []
    for r, m in zip(d.itertuples(), A._ara_maske):
        if not m: tok.append([]); continue
        tok.append(lx.tokenize(r.kanun_adi) * ad_kat + lx.tokenize(r.baslik) * baslik_kat + lx.tokenize(r.metin))
    A2.bm25 = lx.BM25(tok)
    carp = np.ones(len(d), dtype=np.float32)
    temel = set(mz.KISA_AD) | {1475, 3095}
    carp[d["kanun_no"].isin(temel).fillna(False).values] *= (1 + temel_onc)
    carp[(d["tur"] != "madde").values] *= (1 - gecici_ceza)
    eski = A2.bm25.skor
    A2.bm25 = type("B", (), {"skor": lambda self, q: eski(q) * carp})()
    return olc(A2, ad)
for p in [(1, 1, 0, 0), (3, 1, 0, 0), (3, 0, 0, 0), (3, 1, 0.3, 0), (3, 1, 0.3, 0.3), (2, 1, 0.5, 0.3), (3, 0, 0.5, 0.3), (4, 1, 0.5, 0.3)]:
    s = varyant(*p, ad=f"başlık×{p[0]} ad×{p[1]} temel+{p[2]} geçici-{p[3]}")
    if p == (3, 1, 0.3, 0.3):
        for x in s: print("   ", x)
