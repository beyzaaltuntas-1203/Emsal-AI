"""veri_yukle.py - EmsalAI için Yargıtay, Mevzuat ve AYM veri/indeks yükleyicisi.

`emsal_app.py`'nin eski `demo.py` arayüzünü içe aktarmadan hızlı ve temiz başlatılmasını sağlar.
"""
import hashlib
import os

import numpy as np
import pandas as pd

import lexagent_agents as ag
import lexagent_aym as am
import lexagent_core as lx
import lexagent_mevzuat as mz

KOD_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ADAY_MODELLER = ["intfloat/multilingual-e5-base", "intfloat/multilingual-e5-small"]
ANLAM_MODEL = "intfloat/multilingual-e5-small"
ANLAM_UZUNLUK = 256


def _s(x):
    return "" if x is None or (isinstance(x, float) and x != x) else str(x)


def _gpu_var():
    try:
        import torch
        return bool(torch.cuda.is_available())
    except Exception:
        return False


def _emb_yolu(veri_dir, df, model_adi):
    ek = hashlib.md5((model_adi + "|".join(df["id"].astype(str))).encode()).hexdigest()[:10]
    return os.path.join(veri_dir, f"emb_{ek}.npy")


def _yargitay_yukle(veri_dir):
    for ad in ("yerel", "full", "smoke", "demo_mini"):
        yol = os.path.join(veri_dir, f"pilot_islenmis_{ad}.parquet")
        if os.path.exists(yol):
            df = pd.read_parquet(yol).reset_index(drop=True)
            df["karma"] = df["karma"].astype(bool)
            return df, yol
    raise FileNotFoundError(
        f"İşlenmiş Yargıtay verisi bulunamadı ({veri_dir}). "
        "Önce hazır veri paketini kurun veya `demo.py` ile ilk veriyi hazırlayın."
    )


def _mevzuat_yukle(veri_dir):
    v2 = os.path.join(veri_dir, "mevzuat", "mevzuat_maddeler_v2.parquet")
    kanun = os.path.join(veri_dir, "mevzuat", "kanunlar_v1.parquet")
    v1 = os.path.join(veri_dir, "mevzuat", "mevzuat_maddeler_v1.parquet")
    md = None
    if os.path.exists(v2):
        x = pd.read_parquet(v2)
        if "bolucu_surum" in x.columns and str(x["bolucu_surum"].iat[0]) == mz.BOLUCU_SURUM:
            md = x
    if md is None and os.path.exists(kanun):
        md = mz.maddeler_tablosu(pd.read_parquet(kanun, columns=["text", "url"]))
        md["bolucu_surum"] = mz.BOLUCU_SURUM
        md.to_parquet(v2)
    if md is None and os.path.exists(v1):
        md = pd.read_parquet(v1)
    if md is None:
        return None
    return mz.MevzuatArsivi(md)


def _aym_yukle(veri_dir):
    yol = os.path.join(veri_dir, "aym_islenmis_v1.parquet")
    df = None
    if os.path.exists(yol):
        df = pd.read_parquet(yol)
        if "aym_surum" not in df.columns or str(df["aym_surum"].iat[0]) != am.ISLEME_SURUM:
            df = None
    if df is None:
        ham = sorted(
            os.path.join(r, f)
            for r, _, fs in os.walk(os.path.join(veri_dir, "hf_veri", "data", "aym_bb"))
            for f in fs if f.endswith(".parquet")
        )
        if ham:
            df = am.aym_isle_parquet(ham)
            df["aym_surum"] = am.ISLEME_SURUM
            df.to_parquet(yol)
    if df is None:
        return None, None
    df = df.reset_index(drop=True)
    return df, lx.BM25(am.aym_belge_tokenlari(df))


def _model_yukle(model_adi, cihaz):
    from sentence_transformers import SentenceTransformer
    try:
        return SentenceTransformer(model_adi, device=cihaz, local_files_only=True)
    except Exception:
        return SentenceTransformer(model_adi, device=cihaz)


def yukle(veri_dir=None, min_n=20):
    """Tüm veri ve arama indekslerini yükler. Döner: dict(df, ars, mev, aym_df, aym_bm25, model_adi, mev_anlamsal)."""
    veri_dir = veri_dir or os.environ.get("LEXAGENT_VERI", os.path.join(KOD_DIR, "veri"))
    df, _ = _yargitay_yukle(veri_dir)
    gpu = _gpu_var()
    cihaz = "cuda" if gpu else "cpu"

    onbellekli = [m for m in ADAY_MODELLER if os.path.exists(_emb_yolu(veri_dir, df, m))]
    model_adi = onbellekli[0] if onbellekli else ("intfloat/multilingual-e5-base" if gpu else ANLAM_MODEL)
    model_obj = None
    try:
        model_obj = _model_yukle(model_adi, cihaz)
        model_obj.max_seq_length = 384 if gpu else 192
        enc_q = lambda q: model_obj.encode("query: " + q, normalize_embeddings=True, convert_to_numpy=True).astype("float32")
        if onbellekli:
            emb = np.load(_emb_yolu(veri_dir, df, model_adi))
        else:
            belge = [f"{_s(r.court)}. {_s(r.suc)} {_s(r.alt_hukum)}. {_s(r.ret_metni)}" for r in df.itertuples()]
            emb = model_obj.encode(["passage: " + x for x in belge], batch_size=64 if gpu else 16,
                                   normalize_embeddings=True, show_progress_bar=True, convert_to_numpy=True).astype("float32")
            np.save(_emb_yolu(veri_dir, df, model_adi), emb)
        if emb.shape[0] != len(df) or emb.shape[1] != len(enc_q("deneme")):
            raise ValueError(f"Gömme boyutu uyuşmuyor: {emb.shape} / {len(df)}")
    except Exception as e:
        print(f"⚠ Anlamsal arama yüklenemedi, sözcüksel yedeğe geçildi: {type(e).__name__}: {str(e)[:120]}")
        model_adi = "stub-hash (yedek)"
        enc_q = lx.stub_encoder(256)
        emb = enc_q([f"{_s(r.court)}. {_s(r.suc)} {_s(r.alt_hukum)}. {_s(r.ret_metni)}" for r in df.itertuples()])

    ars = ag.Arastirmaci(df, lx.Arama(ag.belge_tokenlari(df), emb, enc_q), min_n=min_n)
    mev = _mevzuat_yukle(veri_dir)

    mev_anlamsal = False
    if mev is not None:
        mev_emb_yolu = os.path.join(veri_dir, f"mevzuat_emb_{mz.gomme_anahtari(mev.df, ANLAM_MODEL, ANLAM_UZUNLUK)}.npy")
        if os.path.exists(mev_emb_yolu):
            try:
                km = model_obj if (model_obj is not None and model_adi == ANLAM_MODEL) else _model_yukle(ANLAM_MODEL, cihaz)
                enc_anlam = lambda q: km.encode("query: " + q, normalize_embeddings=True, convert_to_numpy=True).astype("float32")
                mev.anlamsal_bagla(np.load(mev_emb_yolu), enc_anlam)
                mev_anlamsal = True
            except Exception as e:
                print(f"⚠ Mevzuat anlamsal araması bağlanamadı: {type(e).__name__}: {str(e)[:120]}")

    aym_df, aym_bm25 = _aym_yukle(veri_dir)
    return {
        "df": df,
        "ars": ars,
        "mev": mev,
        "aym_df": aym_df,
        "aym_bm25": aym_bm25,
        "model_adi": model_adi,
        "mev_anlamsal": mev_anlamsal,
    }
