"""teshis.py - Veri paketinin kapsamla ne kadar örtüştüğünü tek komutla gösterir.

Kullanım (EmsalAI-main klasöründe, kapsam.py yanında):
    .\\.venv\\Scripts\\python.exe teshis.py

Çıktının EN SONUNDAki 'ÖZET' bölümünün fotoğrafı yeterlidir. Karar metni yazdırılmaz; yalnızca kolon adları ve sayılar.
"""
import os
import sys

import pandas as pd

import kapsam


def ozet_yargitay(df):
    o = {"toplam": len(df)}
    print("Yargıtay: satır", len(df), "| kolonlar:", list(df.columns))
    if "court" not in df.columns:
        print("  ! court kolonu yok")
        return o
    o["hukuk"] = int(df["court"].astype(str).str.contains("Hukuk", case=False).sum())
    f = kapsam.yargitay_filtrele(df)
    o["kapsam"] = len(f)
    o["is"] = int(f["alan"].str.contains("is").sum())
    o["borclar"] = int(f["alan"].str.contains("borclar").sum())
    f2 = kapsam.yargitay_filtrele(df, {"is", "borclar", "aile"})
    o["aile"] = int(f2["alan"].str.contains("aile").sum())
    o["daireler"] = f["court"].value_counts().head(8).to_dict()
    return o


def ozet_aym(df):
    o = {"toplam": len(df)}
    print("AYM: satır", len(df), "| kolonlar:", list(df.columns))
    try:
        o["kapsam"] = len(kapsam.aym_filtrele(df))
    except KeyError as e:
        print("  ! filtre denenemedi:", e)
    return o


def ozet_mevzuat(df):
    o = {"toplam": len(df)}
    print("Mevzuat: satır", len(df), "| kolonlar:", list(df.columns))
    if "kanun_no" in df.columns:
        sayi = df["kanun_no"].value_counts()
        o["kanunlar"] = {no: int(sayi.get(no, 0)) for no in kapsam.kanunlar({"is", "borclar", "anayasa", "aile"})}
    return o


def main(klasor="veri"):
    sonuc = {}
    for ad, fn in (("pilot_islenmis_yerel.parquet", ozet_yargitay), ("aym_islenmis_v1.parquet", ozet_aym),
                   (os.path.join("mevzuat", "mevzuat_maddeler_v2.parquet"), ozet_mevzuat)):
        yol = os.path.join(klasor, ad)
        print("\n=====", ad)
        if not os.path.exists(yol):
            print("  dosya yok:", yol)
            continue
        sonuc[ad] = fn(pd.read_parquet(yol))
    y = sonuc.get("pilot_islenmis_yerel.parquet", {})
    a = sonuc.get("aym_islenmis_v1.parquet", {})
    m = sonuc.get("mevzuat\\mevzuat_maddeler_v2.parquet", {}) or sonuc.get(os.path.join("mevzuat", "mevzuat_maddeler_v2.parquet"), {})
    print("\n" + "=" * 20, "ÖZET (bu bölümün fotoğrafı yeterli)", "=" * 20)
    print(f"Yargıtay toplam {y.get('toplam')} | Hukuk daireleri {y.get('hukuk')} | kapsama giren (iş+borç) {y.get('kapsam')}")
    print(f"  iş: {y.get('is')} | borç: {y.get('borclar')} | aile (açılırsa): {y.get('aile')}")
    print("  en çok kapsama giren daireler:", y.get("daireler"))
    print(f"AYM toplam {a.get('toplam')} | kapsama giren {a.get('kapsam')}")
    print("Mevzuat madde sayıları:", m.get("kanunlar"))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "veri")
