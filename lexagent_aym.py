"""lexagent_aym.py - EmsalAI · AYM bireysel başvuru kararları katmanı (v1.1)
Hüküm bölümünden karar düzeyinde sonuç çıkarır, olay/konu metnini ayırır, başvuru konusundan hak türünü bulur.
Bağımlılık: lexagent_core. `selftest()` ile doğrulanır.

Sonuç etiketleri (karar düzeyi):
  IHLAL       : hükümde en az bir hak için 'İHLAL EDİLDİĞİNE' (diğer iddialar kabul edilemez olabilir)
  IHLAL_YOK   : esasa girilmiş, 'İHLAL EDİLMEDİĞİNE'; hiçbir hak için ihlal yok
  KARMA       : aynı kararda hem 'İHLAL EDİLDİĞİNE' hem 'İHLAL EDİLMEDİĞİNE' (farklı haklar)
  KABUL_EDILEMEZ : esasa girilmeden yalnızca 'KABUL EDİLEMEZ OLDUĞUNA'
  DUSME       : yalnızca 'DÜŞMESİNE' (feragat, ilgi kaybı vb.)
  ITIRAZ_RED  : idari ret kararına itirazın reddi
  KOTUYE_RED  : başvuru hakkının kötüye kullanılması nedeniyle ret
  BULUNAMADI
Hüküm kalıpları BÜYÜK HARFLE aranır: aynı ifadeler gerekçede küçük harfle de geçer ('ihlal edildiğine ilişkin iddialar')."""
import re
import lexagent_core as lx

AYM_SURUM = "1.1"
ISLEME_SURUM = "1.1"   # yalnızca sonuç/konu/olay çıkarma mantığı değişince artar; işlenmiş tablo önbelleği ve gömme anahtarı buna bağlıdır
# aym_olcum_v1.py (17.067 karar, 3.000'er örnek, bir-dışarıda, aynı başvuru ve aynı gün+bölüm kararları hariç, yalnızca BM25):
OLCUM_NOTU = ("Ön ölçüm: benzer kararlardaki ihlal oranı, esasa girilen başvurularda ihlal / ihlal yok ayrımını AUC≈0,76–0,78 ile sıralıyor "
              "(yalnızca hak türüne bakan taban çizgisi ≈0,54–0,58). Ölçüm, AYM'nin kendi yazdığı konu/olay metinleriyle yapıldı; "
              "sıradan bir anlatımda ayırt edicilik daha düşük olabilir. Esasa girilen kararların çoğu (≈%88) ihlal ile sonuçlanır. "
              "Gösterilen oran bir tahmin değildir.")

_HUKUM_BAS = re.compile(r"(?:^|\s)(?:[IVX]{1,4}\.\s*)?HÜKÜM\b")
_HUKUM_SON = re.compile(r"(?:OY\s*BİRLİĞİYLE|OY\s*ÇOKLUĞUYLA)\s+karar\s+verildi", re.I)
_IHLAL = re.compile(r"İHLAL\s+EDİLDİĞİNE")
_IHLAL_YOK = re.compile(r"İHLAL\s+EDİLMEDİĞİNE")
_KE = re.compile(r"KABUL\s+EDİLE(?:BİLE)?MEZ\s+OLDUĞUNA")
_DUSME = re.compile(r"DÜŞMESİNE")
_KOTUYE = re.compile(r"kötüye\s+kullanılması[^.;]{0,60}REDDİNE")
_ITIRAZ_RED = re.compile(r"idari\s+ret\s+kararına\s+(?:karşı\s+)?(?:yaptığı|yapılan)\s+itirazın\s+REDDİNE", re.I)

ESAS = ("IHLAL", "IHLAL_YOK")
# Not (anlamsal_olcum_v1.py): AYM'de anlamsal (e5-small) arama sonuç sıralamasında BM25'ten zayıf çıktı (AUC 0,66–0,77'ye karşı 0,72–0,78),
# karma ise BM25 ile başa baş. Bu nedenle AYM araması BM25 ile yapılır; gomme_* işlevleri ileride daha büyük model denemesi için durur.
SONUC_ADI = {"IHLAL": "ihlal", "IHLAL_YOK": "ihlal yok", "KARMA": "karma (ihlal + ihlal yok)", "KABUL_EDILEMEZ": "kabul edilemez",
             "DUSME": "düşme", "ITIRAZ_RED": "idari ret itirazı reddi", "KOTUYE_RED": "başvuru hakkının kötüye kullanılması nedeniyle ret", "BULUNAMADI": "belirlenemedi"}

def _s(x):
    return "" if x is None or (isinstance(x, float) and x != x) else str(x)

def hukum_bolumu(text):
    """Son 'HÜKÜM' başlığından 'OY BİRLİĞİYLE/OY ÇOKLUĞUYLA karar verildi'ye kadar. Bulunamazsa ''."""
    t = _s(text)
    ms = list(_HUKUM_BAS.finditer(t))
    if not ms:
        return ""
    p = ms[-1].start()
    e = _HUKUM_SON.search(t, p)
    return t[p:e.end()] if e else t[p:p + 5000]

def _haklar(h):
    """'… hakkının İHLAL EDİLDİĞİNE' -> ['… hakkı'] (ihlal edilen hak adları, sade)."""
    out = []
    for m in _IHLAL.finditer(h):
        on = re.sub(r"\s+", " ", h[max(0, m.start() - 220):m.start()])
        # 'Yargılamanın makul süreyi aşması nedeniyle Anayasa’nın 36. maddesinin İHLAL EDİLDİĞİNE' -> 'Anayasa m. 36'
        # (bölmeden ÖNCE bakılır: aşağıdaki bölme '36. ' ifadesini etiket sanıp keser)
        m2 = re.search(r"Anayasa['’]?n[ıi]n\s+(\d{1,3})\.?\s*maddesinin(?:[^.;]{0,70}?\s(\w+)\s+fıkrasının)?\s*$", on.strip())
        if m2 and not re.search(r"(?:hakkının|hürriyetinin|özgürlüğünün|yasağının|ilkesinin|güvencesinin)\s+(?:ve\s+)?Anayasa", on):
            out.append(f"Anayasa m. {m2.group(1)}" + (f" ({m2.group(2)} fıkra)" if m2.group(2) else ""))
            continue
        on = re.split(r"(?:^|\s)(?:[A-Z]|\d{1,2})\.\s|[,;]\s(?=[A-ZÇĞİÖŞÜ0-9])|Açıklanan gerekçelerle", on)[-1]
        on = re.sub(r"\s+(?:maddi|usul|usule\s+ilişkin)(?:\s+ve\s+(?:maddi|usul))?\s+boyut(?:u|ları)n(?:u|ı)n\s*$", "", on.strip())
        g = re.search(r"([^.;:]*?(?:hakkının|hürriyetinin|özgürlüğünün|yasağının|ilkesinin|güvencesinin))\s*$", on.strip())
        if g:
            ad = re.sub(r"^(?:ve|ile)\s+", "", g.group(1).strip())
            ad = re.sub(r"(hakkı|hürriyeti|özgürlüğü|yasağı|ilkesi|güvencesi)nın$|(hakkı|hürriyeti|özgürlüğü|yasağı|ilkesi|güvencesi)nin$",
                        lambda x: x.group(1) or x.group(2), ad)
            ad = re.sub(r"(hakkı|hürriyeti|özgürlüğü|yasağı|ilkesi|güvencesi)n[ıiuü]n$", r"\1", ad)
            ad = re.sub(r"^.*?(?:güvence\s+altına\s+alınan|maddesinde\s+düzenlenen|maddesinde\s+tanınan)\s+", "", ad)
            out.append(ad[-120:])
    return list(dict.fromkeys(out))

def aym_sonuc_cikar(text):
    """Döner: dict(sonuc, ihlal, ihlal_yok, kabul_edilemez, dusme, haklar, hukum)."""
    h = hukum_bolumu(text)
    a, b, c, d = len(_IHLAL.findall(h)), len(_IHLAL_YOK.findall(h)), len(_KE.findall(h)), len(_DUSME.findall(h))
    if a and b:
        s = "KARMA"
    elif a:
        s = "IHLAL"
    elif b:
        s = "IHLAL_YOK"
    elif c:
        s = "KABUL_EDILEMEZ"
    elif d:
        s = "DUSME"
    elif _ITIRAZ_RED.search(h):
        s = "ITIRAZ_RED"
    elif _KOTUYE.search(h):
        s = "KOTUYE_RED"
    else:
        s = "BULUNAMADI"
    return {"sonuc": s, "ihlal": a, "ihlal_yok": b, "kabul_edilemez": c, "dusme": d, "haklar": _haklar(h) if a else [], "hukum": h}

# ---- bölümler (başlıklar satır sonlarıyla bölünmüş olabilir: 'III. OLAY VE\n\nOLGULAR')
_OLAY = re.compile(r"(?:[IVX]{1,4}\.\s*)?OLAY(?:LAR)?\s+VE\s+OLGULAR")
_OZET = re.compile(r"(?:[IVX]{1,4}\.\s*)?BAŞVURUNUN\s+ÖZETİ")
_KONU = re.compile(r"(?:[IVX]{1,4}\.\s*)?BAŞVURUNUN\s+KONUSU")
_SONRAKI = re.compile(r"(?:[IVX]{1,4}\.\s*)(?:İLGİLİ\s+HUKUK|İNCELE[NM]+E\s+VE\s+GEREKÇE|DEĞERLENDİRME|GİDERİM|HÜKÜM|BAŞVURU\s+SÜRECİ)")

def _bolum(t, bas_re, maks):
    m = bas_re.search(t)
    if not m:
        return ""
    e = _SONRAKI.search(t, m.end())
    return re.sub(r"\s+", " ", t[m.end():e.start() if e else m.end() + maks]).strip()[:maks]

def olay_metni(text, maks=6000):
    """OLAY VE OLGULAR bölümü; yoksa (kısa biçimli kararlar) BAŞVURUNUN ÖZETİ. Değerlendirme/hüküm kısmı ASLA alınmaz."""
    t = _s(text)
    return _bolum(t, _OLAY, maks) or _bolum(t, _OZET, maks)

def konu_metni(text, maks=800):
    """BAŞVURUNUN KONUSU (kısa iddia özeti); yoksa ÖZET'in başı. Kullanıcının kendi anlatımına en yakın kısım."""
    t = _s(text)
    return _bolum(t, _KONU, maks) or _bolum(t, _OZET, maks)

# ---- hak türü (başvuru konusundaki anahtar ifadelerden; taban çizgisi ve filtre için). İlk eşleşen kazanır: özelden genele.
HAK_TURLERI = [
    ("makul_sure", r"makul\s+sürede\s+yargılanma"),
    ("kisi_hurriyeti", r"kişi\s+hürriyeti|tutuklu|tutuklama|gözaltı"),
    ("yasam", r"yaşam\s+hakk"),
    ("kotu_muamele", r"kötü\s+muamele|işkence"),
    ("ifade", r"ifade\s+(?:ve\s+basın\s+)?özgürlüğ|basın\s+özgürlüğ"),
    ("toplanti", r"toplantı\s+ve\s+gösteri|örgütlenme|sendika"),
    ("din", r"din\s+ve\s+vicdan"),
    ("ozel_hayat", r"özel\s+(?:ve\s+aile\s+)?hayat|haberleşme|kişisel\s+veri|konut\s+dokunulmazlığı|aile\s+hayatı"),
    ("mulkiyet", r"mülkiyet\s+hakk"),
    ("egitim", r"eğitim\s+(?:ve\s+öğrenim\s+)?hakk"),
    ("secme", r"seçme|seçilme|siyasi\s+faaliyet"),
    ("esitlik", r"eşitlik|ayrımcılık"),
    ("adil_yargilanma", r"adil\s+yargılanma|mahkemeye\s+erişim|gerekçeli\s+karar|silahların\s+eşitliği|hukuki\s+güvenlik|tanık\s+sorgulama"
                        r"|masumiyet|kanuni\s+hâkim|savunma\s+hakk|hukuki\s+dinlenilme|çelişmeli\s+yargılama|kararların\s+icra"),
]

def hak_turu(konu):
    """Önce '… hakkının ihlal edildiği iddiası' ifadesinden ÖNCEKİ 160 karakterde (iddia edilen hak), bulunamazsa tüm konuda arar."""
    t = lx.tr_lower(_s(konu))
    pencereler = [t[max(0, m.start() - 160):m.start()] for m in re.finditer(r"ihlal\s+edildiği", t)] + [t]
    for p in pencereler[:-1]:
        # 'ihlal edildiği'ne EN YAKIN hak adı: '... tutuklu kaldığı dönemde ... mülkiyet hakkının ihlal edildiği' -> mülkiyet
        aday = [(ms[-1].end(), ad) for ad, d in HAK_TURLERI for ms in [list(re.finditer(d, p))] if ms]
        if aday:
            return max(aday)[1]
    for ad, d in HAK_TURLERI:
        if re.search(d, pencereler[-1]):
            return ad
    return "diger"

# ============================ İşleme (bellek dostu) ============================
def aym_isle_parquet(yollar, olay_maks=3000):
    """AYM bireysel başvuru parquet dosyalarını SATIR GRUBU SATIR GRUBU işler; tam metni bellekte tutmaz.
    Döner: DataFrame(id, esas_no, court, karar_tarihi, year, sonuc, haklar, hak_turu, konu, olay, hukum_ozet)."""
    import pyarrow.parquet as pq, pandas as pd
    parca = []
    for yol in ([yollar] if isinstance(yollar, str) else yollar):
        pf = pq.ParquetFile(yol)
        kol = [c for c in ["id", "esas_no", "court", "karar_tarihi", "year", "text"] if c in pf.schema.names]
        for g in range(pf.num_row_groups):
            x = pf.read_row_group(g, columns=kol).to_pandas()
            r = x["text"].map(aym_sonuc_cikar)
            x["sonuc"] = r.map(lambda v: v["sonuc"])
            x["haklar"] = r.map(lambda v: " | ".join(v["haklar"]))
            x["hukum_ozet"] = r.map(lambda v: re.sub(r"\s+", " ", v["hukum"])[:1500])
            x["konu"] = x["text"].map(konu_metni)
            x["olay"] = x["text"].map(lambda t: olay_metni(t, olay_maks))
            x["hak_turu"] = x["konu"].map(hak_turu)
            parca.append(x.drop(columns=["text"])); del x, r
    d = pd.concat(parca, ignore_index=True)
    d["esas_no"] = d["esas_no"].astype(str)
    return d

def aym_belge_tokenlari(d):
    """Arama temsili: konu + olayın ilk 1800 karakteri. Değerlendirme/hüküm metni ASLA girmez (sonuç sızıntısı olmasın)."""
    return [lx.tokenize(f"{_s(k)} {_s(o)[:1800]}") for k, o in zip(d["konu"], d["olay"])]

def gomme_metinleri(d):
    return [f"{k} {str(o)[:1500]}" for k, o in zip(d["konu"], d["olay"])]

def gomme_anahtari(d, model, uzunluk):
    """Gömme dosyası adı: md5(model | uzunluk | işleme sürümü | karar id'leri)[:10] -> aym_emb_<anahtar>.npy"""
    import hashlib
    return hashlib.md5(f"{model}|{uzunluk}|{ISLEME_SURUM}|".encode() + "|".join(d["id"].astype(str)).encode()).hexdigest()[:10]

def aym_dagilim(sonuclar, min_n=20):
    """Benzer başvuruların sonuç dağılımı. Esasa ilişkin oran yalnızca IHLAL / IHLAL_YOK kararlarından (KARMA hariç), Wilson %95 ile.
    Kabul edilemez ve diğerleri ayrıca sayılır. n < min_n ise oran verilmez."""
    from collections import Counter
    c = Counter(sonuclar)
    n = c["IHLAL"] + c["IHLAL_YOK"]
    r = {"toplam": len(sonuclar), "esas_n": n, "ihlal": c["IHLAL"], "ihlal_yok": c["IHLAL_YOK"], "karma": c["KARMA"],
         "kabul_edilemez": c["KABUL_EDILEMEZ"], "diger": len(sonuclar) - n - c["KARMA"] - c["KABUL_EDILEMEZ"], "yeterli": n >= min_n}
    r["oran"] = c["IHLAL"] / n if n else None
    r["aralik"] = lx.wilson(c["IHLAL"], n)
    return r

def dagilim_metni(r, min_n=20, olcum_notu=""):
    bas = (f"En benzer {r['toplam']} başvurudan **{r['kabul_edilemez']} tanesi kabul edilemez** bulunmuş (esasa girilmemiş)"
           + (f"; karma: {r['karma']}, düşme/diğer: {r['diger']}" if r["karma"] or r["diger"] else "") + ".")
    if not r["yeterli"]:
        s = (f"{bas}\n\n**Esasa girilen yeterli benzer karar yok** ({r['esas_n']}; asgari {min_n}). Bu nedenle ihlal oranı gösterilmiyor.")
    else:
        a, b = r["aralik"]
        s = (f"{bas}\n\n**Esasa girilen {r['esas_n']} benzer kararın dağılımı:** {r['ihlal']} ihlal (%{r['oran']*100:.0f}; %95 aralık "
             f"%{a*100:.0f}–%{b*100:.0f}), {r['ihlal_yok']} ihlal yok.\n\n"
             "_Bu, başvurunuzun sonucuna dair bir tahmin değil, benzer kararlarda görülen sonuçların dağılımıdır._")
    return s + (f"\n\n⚠ {olcum_notu}" if olcum_notu else "")

def selftest(verbose=True):
    def t(ad, kosul, bilgi=""): assert kosul, f"BAŞARISIZ: {ad} {bilgi}"
    k1 = ("I. BAŞVURUNUN KONUSU\n\n1. Başvuru, makul sürede yargılanma hakkının ihlal edildiği iddiasına ilişkindir.\n\nII. BAŞVURU SÜRECİ\n\n2. Süreç.\n\n"
          "III. OLAY VE\n\nOLGULAR\n\n3. Başvurucu 2005 yılında dava açmıştır. Dava 12 yıl sürmüştür.\n\nIV. İLGİLİ HUKUK\n\n4. Mevzuat.\n\n"
          "V. İNCELEME VE GEREKÇE\n\n5. Gerekçe: başvurucunun mülkiyet hakkının ihlal edildiğine ilişkin iddiası açıkça dayanaktan yoksundur.\n\n"
          "VI. HÜKÜM\n\nAçıklanan gerekçelerle;\n\nA. 1. Mülkiyet hakkının ihlal edildiğine ilişkin iddianın açıkça dayanaktan yoksun olması nedeniyle "
          "KABUL EDİLEMEZ OLDUĞUNA,\n\n2. Makul sürede yargılanma hakkına ilişkin iddianın KABUL EDİLEBİLİR OLDUĞUNA,\n\n"
          "B. Anayasa’nın 36. maddesinde güvence altına alınan makul sürede yargılanma hakkının İHLAL EDİLDİĞİNE,\n\n"
          "C. Başvurucuya net 20.000 TL manevi tazminat ÖDENMESİNE, tutukluluğun devamına karar verildiği hususunun\n\n"
          "D. 1/1/2020 tarihinde OYBİRLİĞİYLE karar verildi.\n\nBaşkan\n\n:\n\nAd SOYAD")
    r = aym_sonuc_cikar(k1)
    t("ihlal", r["sonuc"] == "IHLAL" and r["ihlal"] == 1 and r["kabul_edilemez"] == 1, r)
    t("hukum sonu", r["hukum"].endswith("OYBİRLİĞİYLE karar verildi") and "Başkan" not in r["hukum"])
    t("hak adı", r["haklar"] == ["makul sürede yargılanma hakkı"], r["haklar"])
    t("gerekçedeki küçük harf sayılmaz", aym_sonuc_cikar(k1.replace("İHLAL EDİLDİĞİNE", "ihlal edildiğine"))["sonuc"] == "KABUL_EDILEMEZ")
    t("olay", olay_metni(k1) == "3. Başvurucu 2005 yılında dava açmıştır. Dava 12 yıl sürmüştür.", olay_metni(k1))
    t("konu", konu_metni(k1).startswith("1. Başvuru, makul sürede") and "Süreç" not in konu_metni(k1))
    t("hak türü", hak_turu(konu_metni(k1)) == "makul_sure" and hak_turu("ifade özgürlüğünün ihlal edildiği") == "ifade"
      and hak_turu("başka bir şey") == "diger")
    k2 = ("I. BAŞVURUNUN ÖZETİ\n\n1. Başvuru, tutukluluğun hukuka aykırı olduğu iddiasına ilişkindir. Olaylar şöyledir.\n\n"
          "II. DEĞERLENDİRME\n\n2. Anayasa Mahkemesi benzer başvurularda ihlal sonucuna ulaşmıştır.\n\nIII. HÜKÜM\n\n"
          "Açıklanan gerekçelerle; A. Kişi hürriyeti ve güvenliği hakkının İHLAL EDİLMEDİĞİNE, B. Giderlerin başvurucu üzerinde BIRAKILMASINA "
          "1/1/2024 tarihinde OY ÇOKLUĞUYLA karar verildi.")
    r2 = aym_sonuc_cikar(k2)
    t("ihlal yok", r2["sonuc"] == "IHLAL_YOK" and r2["haklar"] == [])
    t("özet biçimi: değerlendirme alınmaz", olay_metni(k2).startswith("1. Başvuru, tutukluluğun") and "ihlal sonucuna" not in olay_metni(k2))
    t("karma", aym_sonuc_cikar(k2.replace("A. Kişi", "A. Mülkiyet hakkının İHLAL EDİLDİĞİNE, Kişi"))["sonuc"] == "KARMA")
    t("düşme", aym_sonuc_cikar("V. HÜKÜM Başvurunun DÜŞMESİNE 1/1/2020 tarihinde OYBİRLİĞİYLE karar verildi.")["sonuc"] == "DUSME")
    t("itiraz ret", aym_sonuc_cikar("V. HÜKÜM Başvurucunun, Komisyonlar Başraportörlüğünün idari ret kararına karşı yaptığı itirazın REDDİNE, "
                                    "18/9/2013 tarihinde OY BİRLİĞİYLE karar verildi.")["sonuc"] == "ITIRAZ_RED")
    t("bulunamadı", aym_sonuc_cikar("hüküm yok")["sonuc"] == "BULUNAMADI")
    t("yazım çeşidi KE", aym_sonuc_cikar("V. HÜKÜM Başvurunun KABUL EDİLEBİLEMEZ OLDUĞUNA, 1/1/2015 tarihinde OY BİRLİĞİYLE karar verildi.")["sonuc"] == "KABUL_EDILEMEZ")
    t("kötüye kullanma", aym_sonuc_cikar("V. HÜKÜM Başvurunun, “başvuru hakkının kötüye kullanılması” nedeniyle REDDİNE, 1/1/2015 tarihinde "
                                         "OY BİRLİĞİYLE karar verildi.")["sonuc"] == "KOTUYE_RED")
    t("madde biçimli hak", aym_sonuc_cikar("V. HÜKÜM C. Yargılamanın makul süreyi aşması nedeniyle Anayasa’nın 36. maddesinin İHLAL EDİLDİĞİNE, "
                                           "1/1/2015 tarihinde OY BİRLİĞİYLE karar verildi.")["haklar"] == ["Anayasa m. 36"]
      and aym_sonuc_cikar("V. HÜKÜM B. Süre aşımı nedeniyle Anayasa'nın 19. maddesinin üçüncü fıkrasının İHLAL EDİLDİĞİNE, C. İfade özgürlüğünün "
                          "İHLAL EDİLDİĞİNE, 1/1/2015 tarihinde OY BİRLİĞİYLE karar verildi.")["haklar"] == ["Anayasa m. 19 (üçüncü fıkra)", "İfade özgürlüğü"]
      and aym_sonuc_cikar("V. HÜKÜM B. Anayasa'nın 17. maddesinde güvence altına alınan yaşam hakkının usul boyutunun İHLAL EDİLDİĞİNE, C. Anayasa'nın "
                          "19. maddesinin -üçüncü fıkrasıyla bağlantılı olarak- dokuzuncu fıkrasının İHLAL EDİLDİĞİNE, 1/1/2015 tarihinde OY BİRLİĞİYLE "
                          "karar verildi.")["haklar"] == ["yaşam hakkı", "Anayasa m. 19 (dokuzuncu fıkra)"])
    t("hak türü iddiadan", hak_turu("kamu görevlisinin tutuklu kaldığı dönemde kesilen aylıklar için faiz verilmemesi nedeniyle mülkiyet hakkının "
                                    "ihlal edildiği iddiasına ilişkindir") == "mulkiyet")
    r3 = aym_dagilim(["IHLAL"] * 18 + ["IHLAL_YOK"] * 4 + ["KABUL_EDILEMEZ"] * 7 + ["KARMA"], min_n=20)
    t("dağılım", r3["esas_n"] == 22 and r3["ihlal"] == 18 and r3["kabul_edilemez"] == 7 and r3["yeterli"]
      and "tahmin değil" in dagilim_metni(r3) and "%82" in dagilim_metni(r3) and "kazanma" not in dagilim_metni(r3).lower())
    t("dağılım yetersiz", "gösterilmiyor" in dagilim_metni(aym_dagilim(["IHLAL"] * 5, 20)) and "%" not in dagilim_metni(aym_dagilim(["IHLAL"] * 5, 20)))
    import pandas as pd, tempfile, os
    yol = os.path.join(tempfile.mkdtemp(), "aym.parquet")
    pd.DataFrame({"id": ["a", "b"], "esas_no": ["2020/1", "2020/2"], "court": ["Birinci Bölüm"] * 2, "karar_tarihi": ["2021-01-01"] * 2,
                  "year": [2021, 2021], "text": [k1, k2]}).to_parquet(yol, row_group_size=1)
    di = aym_isle_parquet(yol)
    t("parquet işleme", list(di["sonuc"]) == ["IHLAL", "IHLAL_YOK"] and "text" not in di.columns and di["olay"].iat[0].startswith("3. Başvurucu")
      and len(aym_belge_tokenlari(di)) == 2 and "ihlal" not in aym_belge_tokenlari(di)[1], aym_belge_tokenlari(di))
    if verbose:
        print(f"lexagent_aym {AYM_SURUM}: selftest GEÇTİ")
    return True

if __name__ == "__main__":
    selftest()
