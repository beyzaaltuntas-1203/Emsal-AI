"""kapsam.py - EmsalAI kapsam ayarı: hangi alanlar, hangi kanunlar, hangi kararlar sistemde kullanılır.

Proje öneri raporuna uygun olarak yalnızca şu alanlar açıktır: iş hukuku, borçlar hukuku, Anayasa
(+ AYM bireysel başvuru kararları) ve (veri yeterliyse) aile hukuku. Diğer tüm kanun ve kararlar dışarıda kalır.

Kullanım (veri yüklenince):
    import kapsam
    alanlar = kapsam.AKTIF_ALANLAR                       # {"is", "borclar", "anayasa"} (+ "aile" açılınca)
    kanun_listesi = kapsam.kanunlar(alanlar)             # MevzuatArsivi.ara(..., kanunlar=kanun_listesi)
    mev = kapsam.mevzuat_filtrele(maddeler_df, alanlar)  # arşiv kurulmadan önce madde tablosunu daralt
    yar = kapsam.yargitay_filtrele(pilot_df, alanlar)    # 'court' ve 'text' kolonlu tablo
    aym = kapsam.aym_filtrele(aym_df, alanlar)           # 'konu', 'olay', 'hak_turu' kolonlu tablo
Alan tespiti anahtar kelime ve kanun numarası eşleşmesine dayanır (basit ve açıklanabilir). Gerçek veri geldikten
sonra isabet oranlarını ölçüp kalıpları ayarlamak gerekir; bu yüzden kalıplar tek yerde (SINYALLER) durur.
"""
import re

# aile hukuku emsal verisi yeterli bulunursa buraya "aile" eklenir
AKTIF_ALANLAR = {"is", "borclar", "anayasa"}

# kanun no -> alan. 6100 HMK yardımcıdır (usul), kullanıcıya ayrı alan olarak sunulmaz.
KANUN_ALANI = {4857: "is", 1475: "is", 7036: "is", 6098: "borclar", 2709: "anayasa", 4721: "aile"}
YARDIMCI_KANUNLAR = {6100}

# Yargıtay kararlarında alan sinyalleri (küçük harfe çevrilmiş metinde aranır)
SINYALLER = {
    "is": r"4857\s+sayılı|\biş\s+kanunu|1475\s+sayılı|7036\s+sayılı|kıdem\s+tazminat|ihbar\s+tazminat|işe\s+iade"
          r"|iş\s+sözleşmesi|iş\s+akdi|fazla\s+(?:çalışma|mesai)|işçilik\s+alacak|işçi\s+alacak|iş\s+mahkemesi"
          r"|iş\s+kazası|meslek\s+hastalığ|hizmet\s+tespit",
    "borclar": r"6098\s+sayılı|türk\s+borçlar\s+kanunu|\btbk\b|818\s+sayılı|kira\s+(?:bedel|sözleşme|akdi|tespit|artış)"
               r"|tahliye|haksız\s+fiil|manevi\s+tazminat|maddi\s+tazminat|eser\s+sözleşme|kefalet|ödünç",
    "aile": r"boşanma|nafaka|velayet|mal\s+rejimi|katılma\s+alacağı|evlilik\s+birliği|ziynet|kişisel\s+ilişki|aile\s+mahkemesi",
}
_SINYAL_RE = {a: re.compile(p) for a, p in SINYALLER.items()}
_HUKUK_RE = re.compile(r"hukuk\s+(?:dairesi|genel\s+kurulu)")

# AYM'de Anayasa alanı için doğrudan alınan hak türleri (lexagent_aym.HAK_TURLERI adları): eşitlik m.10, özel/aile hayatı m.20, sendika/örgütlenme
AYM_HAKLARI = {"esitlik", "ozel_hayat", "toplanti"}   # mülkiyet, adil yargılanma, makul süre çok geniştir: yalnızca anahtar kelimeyle girer


def tr_kucuk(s):
    return str(s if s is not None else "").replace("I", "ı").replace("İ", "i").lower()


def kanunlar(alanlar=None):
    """Seçili alanların kanun numaraları (yardımcı kanunlar dahil), sıralı."""
    alanlar = AKTIF_ALANLAR if alanlar is None else set(alanlar)
    return sorted({n for n, a in KANUN_ALANI.items() if a in alanlar} | YARDIMCI_KANUNLAR)


def metin_alanlari(metin, alanlar=None):
    """Serbest metindeki alan sinyallerine göre {'is','borclar','aile'} alt kümesi (anayasa metinden çıkarılmaz)."""
    alanlar = AKTIF_ALANLAR if alanlar is None else set(alanlar)
    t = tr_kucuk(metin)
    return {a for a, r in _SINYAL_RE.items() if a in alanlar and r.search(t)}


def kapsam_ici_mi(metin, alanlar=None):
    return bool(metin_alanlari(metin, alanlar))


def mevzuat_filtrele(df, alanlar=None, kanun_kolonu="kanun_no"):
    """Madde tablosunu seçili alanların kanunlarına daraltır (indeks sıfırlanır)."""
    liste = kanunlar(alanlar)
    return df[df[kanun_kolonu].astype("Int64").isin(liste).fillna(False)].reset_index(drop=True)


METIN_KOLONLARI = ("text", "konu_etiket", "ret_metni", "son_metin", "karar_sonu")   # sırayla aranır; bulunanların hepsi birleştirilir


def _hucre_metni(x):
    if x is None:
        return ""
    if isinstance(x, str):
        return x
    try:
        return " ".join(str(i) for i in x)       # atıf listesi gibi dizi hücreleri
    except TypeError:
        return "" if x != x else str(x)         # NaN -> boş


def yargitay_etiketle(df, alanlar=None, court_kolonu="court", metin_kolonu=None):
    """Her karar için alan etiketi (virgülle ayrılmış) döndürür; kapsam dışıysa boş metin. df ile aynı indeksli Series.
    Yalnızca Hukuk daireleri ve Hukuk Genel Kurulu; metinde seçili alanlardan en az biri geçmeli.
    metin_kolonu: kolon adı ya da adlar listesi; verilmezse METIN_KOLONLARI içinde bulunanlar ('atif' varsa o da) birleştirilir."""
    if court_kolonu not in df.columns:
        raise KeyError(f"'{court_kolonu}' kolonu yok. Mevcut kolonlar: {list(df.columns)}")
    if metin_kolonu is None:
        kolonlar = [c for c in METIN_KOLONLARI if c in df.columns] + (["atif"] if "atif" in df.columns else [])
    else:
        kolonlar = [metin_kolonu] if isinstance(metin_kolonu, str) else list(metin_kolonu)
    kolonlar = [c for c in kolonlar if c in df.columns]
    if not kolonlar:
        raise KeyError(f"Metin kolonu bulunamadı. Mevcut kolonlar: {list(df.columns)}")
    hukuk = df[court_kolonu].map(lambda c: bool(_HUKUK_RE.search(tr_kucuk(c))))
    metin = df[kolonlar].apply(lambda s: s.map(_hucre_metni)).agg(" ".join, axis=1)
    etiket = metin.map(lambda m: ",".join(sorted(metin_alanlari(m, alanlar))))
    return etiket.where(hukuk, "")


def yargitay_filtrele(df, alanlar=None, court_kolonu="court", metin_kolonu=None):
    """Kapsama giren kararlar (yeni 'alan' kolonuyla); indeks sıfırlanır. Kolon bulunamazsa açık bir hata verir."""
    etiket = yargitay_etiketle(df, alanlar, court_kolonu, metin_kolonu)
    out = df[etiket != ""].copy()
    out["alan"] = etiket[out.index]
    return out.reset_index(drop=True)


def aym_filtrele(df, alanlar=None, hak_kolonu="hak_turu", konu_kolonu="konu", olay_kolonu="olay"):
    """Anayasa alanı açıksa ilgili hak türleri; ayrıca iş/borç/aile anahtar kelimeleri geçen başvurular."""
    alanlar = AKTIF_ALANLAR if alanlar is None else set(alanlar)
    tut = df[hak_kolonu].isin(AYM_HAKLARI) if "anayasa" in alanlar else df[hak_kolonu].map(lambda _: False)
    kon = df[konu_kolonu].fillna("") + " " + df[olay_kolonu].fillna("") if olay_kolonu in df.columns else df[konu_kolonu].fillna("")
    etiket = kon.map(lambda m: ",".join(sorted(metin_alanlari(m, alanlar))))
    out = df[tut | (etiket != "")].copy()
    out["alan"] = etiket[out.index]
    return out.reset_index(drop=True)


def selftest(verbose=True):
    import pandas as pd
    ok = []

    def t(ad, k):
        ok.append(bool(k))
        if verbose:
            print(("OK  " if k else "HATA"), ad)
    t("kanun listesi", kanunlar() == [2709, 4857, 1475, 7036, 6098, 6100] or kanunlar() == sorted([2709, 4857, 1475, 7036, 6098, 6100]))
    t("aile kapalıyken TMK yok", 4721 not in kanunlar() and 4721 in kanunlar({"aile"}))
    t("iş sinyali", metin_alanlari("Davacı işçinin kıdem tazminatı ve ihbar tazminatı talebi") == {"is"})
    t("İ/I dönüşümü", metin_alanlari("4857 SAYILI İŞ KANUNU'NUN 17. MADDESİ") == {"is"})
    t("borç sinyali", metin_alanlari("Kira bedelinin tespiti ve tahliye davası") == {"borclar"})
    t("aile kapalıyken boşanma yok", metin_alanlari("boşanma ve nafaka") == set() and metin_alanlari("boşanma ve nafaka", {"aile"}) == {"aile"})
    t("alt mahkeme adı sinyali", metin_alanlari("İstanbul Anadolu 6. İş Mahkemesi, taraflar arasında") == {"is"}
      and metin_alanlari("Ankara 3. Aile Mahkemesi", {"aile"}) == {"aile"})
    t("ceza metni dışarıda", metin_alanlari("Sanığın hırsızlık suçundan cezalandırılması") == set())
    yar = pd.DataFrame({"court": ["9. Hukuk Dairesi", "9. Ceza Dairesi", "3. Hukuk Dairesi", "Hukuk Genel Kurulu"],
                        "text": ["işe iade davası", "işe iade davası", "tapu iptali", "Haksız fiil nedeniyle manevi tazminat"]})
    r = yargitay_filtrele(yar)
    t("yargıtay: hukuk dairesi + sinyal", list(r["court"]) == ["9. Hukuk Dairesi", "Hukuk Genel Kurulu"] and list(r["alan"]) == ["is", "borclar"])
    t("etiket serisi df ile aynı indeksli", list(yargitay_etiketle(yar)) == ["is", "", "", "borclar"])
    try:
        yargitay_filtrele(pd.DataFrame({"x": [1]})); t("kolon hatası", False)
    except KeyError:
        t("kolon hatası", True)
    mev = pd.DataFrame({"kanun_no": [4857, 5237, 6098, 2709, 6100, 4721], "madde_no": list("123456")})
    t("mevzuat daraltma", sorted(mevzuat_filtrele(mev)["kanun_no"]) == [2709, 4857, 6098, 6100])
    aym = pd.DataFrame({"hak_turu": ["mulkiyet", "ifade", "diger", "yasam"],
                        "konu": ["x", "y", "İşe iade ve kıdem tazminatı", "z"], "olay": ["", "", "", ""]})
    t("aym filtre", list(aym_filtrele(aym)["hak_turu"]) == ["diger"])
    aym2 = pd.DataFrame({"hak_turu": ["esitlik", "mulkiyet", "adil_yargilanma"], "konu": ["a", "b", "işe iade davası uzun sürdü"], "olay": ["", "", ""]})
    t("aym: eşitlik doğrudan, adil yargılanma yalnız anahtar kelimeyle", list(aym_filtrele(aym2)["hak_turu"]) == ["esitlik", "adil_yargilanma"])
    gercek = pd.DataFrame({"court": ["22. Hukuk Dairesi", "3. Ceza Dairesi"], "konu_etiket": ["işçilik alacakları", "hırsızlık"],
                           "ret_metni": [None, ""], "son_metin": ["gerekçe", "x"], "atif": [["TBK 344"], []]})
    r2 = yargitay_filtrele(gercek)
    t("gerçek kolon adları (konu_etiket, atif listesi)", list(r2["court"]) == ["22. Hukuk Dairesi"] and r2["alan"][0] == "borclar,is")
    assert all(ok), "kapsam selftest başarısız"
    return True


if __name__ == "__main__":
    selftest()
