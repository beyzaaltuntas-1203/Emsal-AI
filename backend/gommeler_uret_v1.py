"""Mevzuat maddeleri ve AYM kararları için anlamsal gömme (embedding) üretir (v1).
Kullanım: python3 gommeler_uret_v1.py <veri_klasörü> [mevzuat|aym|hepsi]
  <veri_klasörü> içinde: mevzuat/kanunlar_v1.parquet ve/veya hf_veri/data/aym_bb/*.parquet
Çıktı (aynı klasöre): mevzuat_emb_<anahtar>.npy, aym_emb_<anahtar>.npy  (float16, satır sırası tabloyla aynı)
Anahtar = md5(model | modül sürümü | satır kimlikleri)[:10]; demo yalnızca anahtarı tutan dosyayı kullanır.
İşlemcide: mevzuat ≈10 dk, AYM ≈8 dk (4 çekirdek). GPU varsa kendiliğinden kullanılır."""
import sys, os, time, hashlib
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lexagent_core as lx, lexagent_mevzuat as mz, lexagent_aym as am

MODEL = "intfloat/multilingual-e5-small"     # demonun işlemci modeli; sorgular da bununla kodlanır
UZUNLUK = 256

def mevzuat_metinleri(df):
    return mz.gomme_metinleri(df)

def mevzuat_anahtar(df):
    return mz.gomme_anahtari(df, MODEL, UZUNLUK)

def aym_metinleri(d):
    return am.gomme_metinleri(d)

def aym_anahtar(d):
    return am.gomme_anahtari(d, MODEL, UZUNLUK)

def kodla(metinler, model, parti=32):
    idx = [i for i, t in enumerate(metinler) if t]
    boyut = (getattr(model, "get_embedding_dimension", None) or model.get_sentence_embedding_dimension)()
    E = np.zeros((len(metinler), boyut), dtype=np.float16)
    t0 = time.time()
    for b in range(0, len(idx), 2048):
        p = idx[b:b + 2048]
        E[p] = model.encode(["passage: " + metinler[i] for i in p], batch_size=parti, normalize_embeddings=True,
                            convert_to_numpy=True).astype(np.float16)
        print(f"  {min(b + 2048, len(idx))}/{len(idx)} ({time.time() - t0:.0f} sn)", flush=True)
    return E

if __name__ == "__main__":
    VERI, NE = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "hepsi")
    from sentence_transformers import SentenceTransformer
    import torch
    model = SentenceTransformer(MODEL, device="cuda" if torch.cuda.is_available() else "cpu")
    model.max_seq_length = UZUNLUK
    if NE in ("mevzuat", "hepsi"):
        df = mz.MevzuatArsivi(mz.maddeler_tablosu(pd.read_parquet(os.path.join(VERI, "mevzuat", "kanunlar_v1.parquet"),
                                                                     columns=["text", "url"]))).df
        yol = os.path.join(VERI, f"mevzuat_emb_{mevzuat_anahtar(df)}.npy")
        print(f"Mevzuat: {len(df)} satır -> {yol}")
        np.save(yol, kodla(mevzuat_metinleri(df), model))
    if NE in ("aym", "hepsi"):
        ham = sorted(os.path.join(r, f) for r, _, fs in os.walk(os.path.join(VERI, "hf_veri", "data", "aym_bb")) for f in fs if f.endswith(".parquet"))
        d = am.aym_isle_parquet(ham).reset_index(drop=True)
        yol = os.path.join(VERI, f"aym_emb_{aym_anahtar(d)}.npy")
        print(f"AYM: {len(d)} karar -> {yol}")
        np.save(yol, kodla(aym_metinleri(d), model))
    print("BİTTİ")
