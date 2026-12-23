"""lexagent_mevzuat.py - EmsalAI mevzuat katmanı (v1.3)
Kanun metnini madde madde böler, kısaltma/kanun no ile madde getirir, maddeler içinde arama yapar,
metindeki kanun maddesi atıflarını bulur ve mevzuat tablosunda doğrular (v1.1).
Bağımlılık: lexagent_core, pandas, numpy. `selftest()` ile doğrulanır."""
import re
import numpy as np
import pandas as pd
import lexagent_core as lx

MEVZUAT_SURUM = "1.3"
BOLUCU_SURUM = "1.2"   # yalnızca madde bölme mantığı değişince artar; madde tablosu önbelleği ve gömme anahtarı buna bağlıdır

# Kararlarda geçen kısaltma -> kanun numarası. MÜLGA kanunlar yürürlükteki mevzuat setinde bulunmaz.
KISALTMA = {
    "ANAYASA": 2709, "AY": 2709, "TCK": 5237, "CMK": 5271, "HMK": 6100, "TBK": 6098, "TTK": 6102, "TMK": 4721,
    "İİK": 2004, "İYUK": 2577, "FSEK": 5846, "İK": 4857, "İŞK": 4857, "KVKK": 6698, "TKHK": 6502,
    "SGK": 5510, "KMK": 634, "KTK": 2918, "HUAK": 6325, "İMK": 7036,
    "BK": 818, "MK": 743, "CMUK": 1412, "HUMK": 1086, "ESKİ_İK": 1475,
}
MULGA = {818: "Borçlar Kanunu (yerini 6098 sayılı TBK aldı)", 743: "Medeni Kanun (yerini 4721 sayılı TMK aldı)",
         1412: "Ceza Muhakemeleri Usulü Kanunu (yerini 5271 sayılı CMK aldı; bazı hükümler geçici olarak uygulanır)",
         1086: "Hukuk Usulü Muhakemeleri Kanunu (yerini 6100 sayılı HMK aldı)"}

# Kanun no -> gösterimde kullanılan kısa ad (ilk tercih edilen)
KISA_AD = {}
for _k, _v in KISALTMA.items():
    if _k not in ("AY", "ESKİ_İK", "İŞK"):
        KISA_AD.setdefault(_v, _k)
KISA_AD[2709] = "Anayasa"
# Aramada hafif öncelik verilen temel kanunlar (kısaltması olanlar + kıdem tazminatı m.14 için 1475, faiz için 3095)
TEMEL_KANUNLAR = set(KISA_AD) - set(MULGA) | {1475, 3095}

# ---- madde başlangıcı: "MADDE 1-", "Madde 12 –", "EK MADDE 3-", "GEÇİCİ MADDE 1 -", "MADDE 5/A-",
#      v1.2: "MADDE 61. -", "MADDE 464<yumuşak tire>-" ve tiresiz "MADDE 428 İşyerinin" (yalnızca sırayı sürdürüyorsa)
_MADDE_BAS = re.compile(
    r"(?<![\wçğıöşüÇĞİÖŞÜ])(?:(EK|GEÇİCİ|Ek|Geçici)\s+)?(?:MADDE|Madde)\s+(\d{1,4})(?:\s*/\s*([A-ZÇĞİÖŞÜ]))?"
    r"(?:\s*\.?\s*\xad?\s*[-–—]\s*|(?P<tiresiz>\s+(?=[A-ZÇĞİÖŞÜ(])))")
_BOLUM = re.compile(r"^\s*(?:[A-ZÇĞİÖŞÜ]+\s+)?(?:KISIM|BÖLÜM|KİTAP|AYIRIM|KISIM)\b|^\s*BAŞLANGIÇ\s*$")
# Kanun sonundaki "… TARİHLİ VE 2709 SAYILI KANUNA İŞLENEMEYEN HÜKÜMLER" bölümü: başka kanunların maddeleri
_ISLENEMEYEN = re.compile(r"İŞLENEMEYEN\s+HÜKÜMLER")
_ISL_BAS = re.compile(r"\d{1,2}[./]\d{1,2}[./]\d{4}\s+TARİH|\d{1,5}\s+SAYILI")

def _islenemeyen_siniri(t):
    """'9/6/1932 TARİHLİ VE 2004 SAYILI İCRA VE İFLAS KANUNUNA İŞLENEMEYEN HÜKÜMLER' başlığının BAŞLANGICI (yoksa len(t)).
    Başlık başı: geriye 250 karakterlik pencerede tarih/'N SAYILI' ile başlayan ve İŞLENEMEYEN'e kadar küçük harf içermeyen en erken nokta."""
    m = _ISLENEMEYEN.search(t)
    if not m:
        return len(t)
    pb = max(0, m.start() - 250)
    for a in _ISL_BAS.finditer(t, pb, m.start()):
        if not re.search(r"[a-zçğıöşü]", t[a.start():m.start()]):
            return a.start()
    k = m.start()
    while k > 0 and not re.search(r"[a-zçğıöşü.;:)]", t[k - 1]):
        k -= 1                                            # büyük harfli başlık sözcüklerinin başına dön
    return k
# Düz metinde başlık ayırma: bölüm başlıkları ve madde öncesi etiketler (III., 2., E., a))
_BOLUM_DUZ = re.compile(r"\b(?:[A-ZÇĞİÖŞÜ]{3,}\s+)(?:KISIM|BÖLÜM|KİTAP|AYIRIM|ALT\s+BÖLÜM|BAP|FASIL|FASIL)\b|\bBAŞLANGIÇ\b|\bKISIM\b|\bBÖLÜM\b|\bBAP\b|\bFASIL\b")
_ETIKET = re.compile(r"^(?:[IVXLC]{1,7}|[A-ZÇĞİÖŞÜ]|[a-zçğıöşü]|\d{1,3})$")

def kanun_meta(text, url=""):
    t = lx_s(text)
    no = re.search(r"Kanun\s+Numaras[ıi]\s*:\s*(\d+)", t)
    if not no and url:
        no = re.search(r"MevzuatNo=(\d+)", url)
    kabul = re.search(r"Kabul\s+Tarihi\s*:\s*([\d./]+)", t)
    ad = t.split("Kanun Numarası")[0].strip() if "Kanun Numarası" in t else t.strip().split("\n")[0][:200]
    ad = re.sub(r"\s+", " ", ad)[:250]
    degistirici = bool(re.search(r"İlgili\s+Kanunlara?\s+işlenmiştir", t)) or bool(re.search(r"DEĞİŞİKLİK\s+YAPILMASINA\s+DAİR", ad))
    return {"kanun_no": int(no.group(1)) if no else None, "kanun_adi": ad, "kabul_tarihi": kabul.group(1) if kabul else "",
            "degistirici": degistirici}

def lx_s(x):
    return "" if x is None or (isinstance(x, float) and x != x) else str(x)

def _baslik_ayir(onceki):
    """Önceki parçanın sonundaki madde başlığını ayırır. Döner: (temiz_onceki, baslik).
    Satır sonlu metinde kısa son satır(lar); düz (tek satır) metinde son gerçek cümle sonundan sonra kalan kısım."""
    if "\n" not in onceki:
        return _baslik_ayir_duz(onceki)[:2]
    satirlar = onceki.rstrip().split("\n")
    baslik = ""
    while satirlar:
        s = satirlar[-1].strip()
        if not s:
            satirlar.pop(); continue
        if len(s) <= 90 and not re.search(r"[.;:]$", s):
            if _BOLUM.search(s) or s.isupper():
                satirlar.pop(); continue          # bölüm/kısım başlığı: atılır
            if not baslik:
                baslik = s; satirlar.pop(); continue
        break
    return "\n".join(satirlar).strip(), baslik

def _baslik_ayir_duz(onceki, pencere=320, azami=150):
    """Düz metin: '... yükümlüdür. III. İşçinin borçları 2. Malzeme ve iş araçları' -> başlık 'Malzeme ve iş araçları'.
    Son 'gerçek' cümle sonu: . ; : ! ? ) ] ” " ve ardından boşluk; ancak 'III.', '2.', 'E.', 'a)' gibi etiketler cümle sonu sayılmaz.
    Kalan kısım çok uzunsa (azami) başlık yok sayılır ve metin değiştirilmez."""
    t = onceki.rstrip()
    bas = max(0, len(t) - pencere)
    kuyruk = t[bas:]
    son = None
    for m in re.finditer(r"[.;:!?)\]”\"](?=\s|$)", kuyruk):
        onceki_sozcuk = re.search(r"(\S+)$", kuyruk[:m.start()])
        sozcuk = onceki_sozcuk.group(1).lstrip("([") if onceki_sozcuk else ""
        if m.group() in ".)" and _ETIKET.match(sozcuk):
            continue                                  # numaralandırma etiketi
        if m.group() == "]" and re.fullmatch(r"\[?\d{1,4}", sozcuk):
            continue                                  # dipnot işareti [17]
        son = m.end()
    # eski kanun üslubu: başlık iki nokta ile biter ('Kavşaklarda geçiş hakkı:'); son 'gerçek' cümle sonu bu iki noktadır
    if son is not None and son == len(kuyruk.rstrip()) and kuyruk.rstrip().endswith(":"):
        onc = None
        for m in re.finditer(r"[.;:!?)\]”\"](?=\s)", kuyruk[:son - 1]):
            sz = re.search(r"(\S+)$", kuyruk[:m.start()])
            sz = sz.group(1).lstrip("([") if sz else ""
            if m.group() in ".)" and _ETIKET.match(sz):
                continue
            onc = m.end()
        if onc is not None:
            aday = kuyruk[onc:son - 1].strip()
            aday = re.sub(r"\[\d{1,4}\]", " ", aday)
            aday = re.split(r"(?:(?<=\s)|^)(?:[IVXLC]{1,7}|[A-ZÇĞİÖŞÜ]|\d{1,3}|[a-zçğıöşü]{1,2})(?:\.|\s*[-–])\s+", " " + aday)[-1].strip()
            aday = re.sub(r"(?:\s+\d{1,3})+$", "", aday)
            b2 = list(_BOLUM_DUZ.finditer(aday))
            if b2:
                aday = _bolum_adini_at(aday[b2[-1].end():])
            if aday and len(aday) <= 100 and re.match(r"[A-ZÇĞİÖŞÜ]", aday) and not re.search(r"[.;]", aday):
                return t[:bas + onc].strip(), aday, ""
        return onceki, "", ""
    if son is None:
        return onceki, "", ""
    kalan = kuyruk[son:].strip()
    if not kalan:
        return onceki, "", ""
    govde = t[:bas + son].strip()
    ham_kalan = kalan
    # bölüm başlıklarından sonrasını al (ör. 'BİRİNCİ AYIRIM Görev Görevin belirlenmesi')
    b = list(_BOLUM_DUZ.finditer(kalan))
    bolum_vardi = bool(b)
    if b:
        kalan = kalan[b[-1].end():]
    kalan = re.sub(r"\[\d{1,4}\]", " ", kalan)        # dipnot işaretleri
    # etiket zincirini at: 'III. İşçinin özel borçları 1. İşin yapılması' -> son etiketten sonrası
    parcalar = re.split(r"(?:(?<=\s)|^)(?:[IVXLC]{1,7}|[A-ZÇĞİÖŞÜ]|\d{1,3}|[a-zçğıöşü]{1,2})(?:\.|\s*[-–])\s+|(?:(?<=\s)|^)[a-zçğıöşü]\)\s+", " " + kalan)
    kalan = re.sub(r"\s+", " ", parcalar[-1]).strip(" -–—:")
    kalan = re.sub(r"(?:\s+\d{1,3})+$", "", kalan)          # köşeli parantezsiz dipnot numaraları: 'Belirlenmesi 2'

    if bolum_vardi and len(parcalar) == 1:
        kalan = _bolum_adini_at(kalan)
    if not kalan or len(kalan) > azami or kalan.isupper() and len(kalan) > 3 and not re.search(r"[a-zçğıöşü]", kalan):
        return govde, "", ""
    if not re.match(r"[A-ZÇĞİÖŞÜ(\"“]", kalan):
        return onceki, "", ""                         # başlık büyük harfle başlamalı; değilse dokunma
    return govde, kalan, _ust_temizle(ham_kalan, kalan)

def _ust_temizle(ham, baslik):
    """Başlıktan önceki üst bölüm/etiket metni -> sade bölüm adı ('E. Kira bedeli I.' -> 'Kira bedeli'). Arama için kullanılır."""
    p = ham.rfind(baslik.split()[0]) if baslik else -1
    u = ham[:p] if p > 0 else ""
    u = _BOLUM_DUZ.sub(" ", u)
    u = re.sub(r"\[\d{1,4}\]|\b(?:[IVXLC]{1,7}|[A-ZÇĞİÖŞÜ]|\d{1,3}|[a-zçğıöşü]{1,2})(?:\.|\)|\s*[-–](?=\s))", " ", u)
    u = re.sub(r"\b(?:BİRİNCİ|İKİNCİ|ÜÇÜNCÜ|DÖRDÜNCÜ|BEŞİNCİ|ALTINCI|YEDİNCİ|SEKİZİNCİ|DOKUZUNCU|ONUNCU|ON|YİRMİNCİ|YİRMİ|OTUZUNCU)\b|\d+", " ", u)
    return re.sub(r"\s+", " ", u).strip(" -–—:,")[:200]

_BAGLAC = {"ve", "ile", "veya", "ya", "da", "de", "ilişkin", "dair", "için", "olan", "bazı"}

def _bolum_adini_at(kalan):
    """'Genel Hükümler Amaç' -> 'Amaç'; 'Amaç, Kapsam ve Tanımlar Amaç' -> 'Amaç'; 'Görev Görevin belirlenmesi ve niteliği' -> 'Görevin belirlenmesi ve niteliği'.
    Bölüm adı Her Sözcüğü Büyük yazılır (bağlaçlar hariç); madde başlığı cümle düzenindedir. Başlık, bölüm adından sonraki ilk
    'cümle düzeni' kısmının başındaki büyük harfli sözcükten başlar; hiç küçük harfli (bağlaç dışı) sözcük yoksa son sözcüktür."""
    s_ = kalan.split()
    if not s_:
        return kalan
    kucuk = [i for i, w in enumerate(s_) if re.match(r"[a-zçğıöşü]", w)
             and not (w.strip(",") in _BAGLAC and i + 1 < len(s_) and re.match(r"[A-ZÇĞİÖŞÜ]", s_[i + 1]))]
    ilk = kucuk[0] - 1 if kucuk else len(s_) - 1
    return " ".join(s_[max(ilk, 0):])

def mevzuat_bol(text):
    """Kanun metnini maddelere böler. Döner: [{tur, madde_no, baslik, metin, islenmis}]
    tur: madde | ek | gecici | islenemeyen (kanun sonundaki 'KANUNA İŞLENEMEYEN HÜKÜMLER' bölümündekiler)."""
    t = lx_s(text)
    sinir = _islenemeyen_siniri(t)
    ham = list(_MADDE_BAS.finditer(t))
    # tiresiz eşleşme yalnızca aynı türdeki madde sırasını sürdürüyorsa kabul edilir
    m, son_no = [], {}
    for x in ham:
        on = lx.tr_upper(x.group(1) or "")
        tur = {"EK": "ek", "GEÇİCİ": "gecici"}.get(on, "madde")
        n = int(x.group(2))
        if x.group("tiresiz") is not None:
            if x.start() >= sinir or n != son_no.get(tur, 0) + 1:
                continue
        m.append((x, tur))
        if x.start() < sinir and not x.group(3):
            son_no[tur] = n
    out = []
    for j, (x, tur) in enumerate(m):
        bitis = m[j + 1][0].start() if j + 1 < len(m) else len(t)
        if x.start() < sinir < bitis:
            bitis = sinir                                 # asıl metnin son maddesi ek bölüme taşmasın
        govde = t[x.end():bitis]
        sonraki_ust = ""
        if j + 1 < len(m) and bitis != sinir:
            if "\n" in govde:
                govde, sonraki_baslik = _baslik_ayir(govde)
            else:
                govde, sonraki_baslik, sonraki_ust = _baslik_ayir_duz(govde)
        else:
            sonraki_baslik = ""
        no = x.group(2) + (f"/{x.group(3)}" if x.group(3) else "")
        out.append({"tur": "islenemeyen" if x.start() >= sinir else tur, "madde_no": no, "baslik": "",
                    "metin": re.sub(r"[ \t]+", " ", govde).strip(), "_sonraki_baslik": sonraki_baslik, "_sonraki_ust": sonraki_ust})
    bolum = ""
    for j in range(len(out)):
        if j == 0:
            on = t[:m[0][0].start()] if m else ""
            if "\n" in on:
                out[j]["baslik"], ust = _baslik_ayir(on)[1], ""
            else:
                _, out[j]["baslik"], ust = _baslik_ayir_duz(on)
        else:
            out[j]["baslik"], ust = out[j - 1]["_sonraki_baslik"], out[j - 1]["_sonraki_ust"]
        if ust:
            bolum = ust                                   # bölüm adı yenisi gelene kadar sonraki maddelere taşınır
        out[j]["bolum"] = bolum if out[j]["tur"] != "islenemeyen" else ""
    for o in out:
        o.pop("_sonraki_baslik"); o.pop("_sonraki_ust")
        if o["tur"] == "islenemeyen":
            o["baslik"] = ""
    # "MADDE 1 ila MADDE 27- İlgili Kanunlara işlenmiştir." gibi işlenmiş değişiklik maddeleri işaretlenir
    for o in out:
        o["islenmis"] = bool(re.match(r"^\s*İlgili\s+Kanunlara?\s+işlenmiştir", o["metin"]))
    return out

def maddeler_tablosu(kanunlar_df):
    """kanunlar_df: en az text, url sütunları. Döner: madde düzeyinde DataFrame."""
    satir = []
    for r in kanunlar_df.itertuples():
        meta = kanun_meta(r.text, getattr(r, "url", ""))
        if meta["kanun_no"] is None and getattr(r, "law_number", None) == getattr(r, "law_number", None) and getattr(r, "law_number", None):
            meta["kanun_no"] = int(r.law_number)
        for o in mevzuat_bol(r.text):
            satir.append({**meta, **o, "url": lx_s(getattr(r, "url", ""))})
    d = pd.DataFrame(satir)
    if len(d):
        d["anahtar"] = d.apply(lambda x: _anahtar(x["kanun_no"], x["tur"], x["madde_no"]), axis=1)
    return d

def _no_int(x):
    """6098, 6098.0, '6098' -> 6098; boş/NaN -> None. (Tabloda tek bir None, pandas sütununu float yapar.)"""
    try:
        if x is None or (isinstance(x, float) and x != x):
            return None
        return int(float(x))
    except (TypeError, ValueError):
        return None

def _anahtar(kanun_no, tur, madde_no):
    return f"{_no_int(kanun_no)}|{tur}|{lx.tr_upper(str(madde_no)).replace(' ', '')}"

# ---- kararlardaki "4857 sayılı Kanun'un 17. maddesi" tipi atıflar
_SAYILI = re.compile(r"(\d{3,4})\s+sayılı\s+[^.;]{0,80}?(?:Kanun|Yasa)\w*\s*['’]?\w{0,4}\s+(\d{1,4})\s*(?:\.|['’]?\s*(?:inci|ıncı|üncü|uncu|nci|ncı|ncü|ncu))?\s*madde", re.I)

def sayili_atif_cikar(text):
    """Döner: [(kanun_no, madde_no)] tekilleştirilmiş."""
    return sorted({(int(a), b) for a, b in _SAYILI.findall(lx_s(text))})

# "TBK 344", "TBK'nın 344.", "TBK m. 344", "TBK md. 344", "İİK 68/a" (alt bent atılır). "AY" atlanır: "3 AY 15 GÜN" ile karışır.
_KISA_ADLAR = sorted((k for k in KISALTMA if k not in ("AY", "ESKİ_İK", "ANAYASA")), key=len, reverse=True)
_KISA_RE = re.compile(r"(?<![\wçğıöşüÇĞİÖŞÜ])(" + "|".join(map(re.escape, _KISA_ADLAR)) +
                      r")(?:['’][a-zçğıöşü]{1,4})?\s+(?:m\.|md\.|madde)?\s*(\d{1,4})(?!\d)(?![/.]\d)")
_ANAYASA_RE = re.compile(r"Anayasa(?:['’]?n[ıi]n)?\s+(\d{1,3})\s*(?:\.|['’]?\s*(?:inci|ıncı|üncü|uncu|nci|ncı|ncü|ncu))?\s*madde", re.I)
_SAYILI_M = re.compile(r"(\d{3,4})\s+sayılı\s+[^;\n]{0,80}?(?:Kanun|Yasa)\w*\s+m\.\s*(\d{1,4})", re.I)

def metinden_atiflar(text):
    """Metindeki kanun maddesi atıfları (kısaltmalı + 'N sayılı Kanun ... M. madde' + Anayasa).
    Döner: [(gösterim, kanun_no, madde_no)] tekilleştirilmiş, sıralı. Kanun no bilinmeyen kısaltma olmaz (harita sabit)."""
    t = lx_s(text)
    out = {}
    for a, n in _KISA_RE.findall(t):
        no = KISALTMA[a]
        out.setdefault((no, n), f"{a} {n}")
    for n in _ANAYASA_RE.findall(t):
        out.setdefault((2709, n), f"Anayasa {n}")
    for a, n in list(_SAYILI.findall(t)) + list(_SAYILI_M.findall(t)):
        no = int(a)
        out.setdefault((no, n), f"{KISA_AD[no]} {n}" if no in KISA_AD else f"{no} sayılı Kanun m. {n}")
    return sorted(((g, no, n) for (no, n), g in out.items()), key=lambda x: (x[1], int(x[2])))

def atif_ayristir(atif):
    """'TBK 344' -> (6098, '344'); tanınmazsa None."""
    m = re.match(r"^\s*(\S+)\s+(?:m\.\s*)?(\d{1,4})\s*$", lx_s(atif))
    if not m:
        return None
    a = lx.tr_upper(m.group(1))
    if a.isdigit():
        return int(a), m.group(2)
    no = KISALTMA.get(a)
    return (no, m.group(2)) if no else None

def kisa_kunye(kanun_no, madde_no, tur="madde"):
    kanun_no = _no_int(kanun_no)
    on = {"ek": "Ek ", "gecici": "Geçici "}.get(tur, "")
    ad = KISA_AD.get(kanun_no)
    if ad == "Anayasa":
        return f"Anayasa {on}m. {madde_no}"
    return f"{ad} {on}m. {madde_no}" if ad else f"{kanun_no} sayılı Kanun {on}m. {madde_no}"

class MevzuatArsivi:
    def __init__(self, maddeler_df):
        d = maddeler_df.reset_index(drop=True).copy()
        d["degistirici"] = d["degistirici"].astype(bool)
        d["islenmis"] = d["islenmis"].fillna(False).astype(bool)
        for c in ("kanun_adi", "baslik", "metin", "url", "madde_no", "tur"):
            d[c] = d[c].map(lx_s)
        d["kanun_no"] = d["kanun_no"].map(_no_int).astype("Int64")
        # anahtar her zaman burada yeniden hesaplanır (v1.0 tablolarında float kanun no -> '6098.0|...' sorunu)
        d["anahtar"] = [_anahtar(a, b, c) for a, b, c in zip(d["kanun_no"], d["tur"], d["madde_no"])]
        self.df = d
        self._ara_maske = (~d["degistirici"]) & (~d["islenmis"].astype(bool))
        # Aynı anahtar birden çok kez geçebilir (ör. değiştirici kanunlardaki alıntılar, aynı numaralı iki kayıt).
        # Öncelik: asıl (değiştirici olmayan, işlenmemiş) metindeki İLK kayıt. Tekrar sayısı 'coklu' ile bildirilir.
        # Aynı numarayı taşıyan farklı kanunlar da vardır (ör. 657: 1965 Devlet Memurları K. ve 1925 tarihli başka bir kanun):
        # o zaman en çok maddesi olan kanun önce gelir; 'coklu' ile uyarılır.
        boy = d.groupby(["kanun_no", "kanun_adi"], dropna=False)["madde_no"].transform("size").values
        sira = sorted(range(len(d)), key=lambda i: (not bool(self._ara_maske.iat[i]), -int(boy[i]), i))
        self._idx, self._adet = {}, {}
        for i in sira:
            k = d["anahtar"].iat[i]
            self._idx.setdefault(k, i)
            if bool(self._ara_maske.iat[i]):
                self._adet[k] = self._adet.get(k, 0) + 1
        if "bolum" not in d.columns:
            d["bolum"] = ""                               # v1.0/v1.1 tabloları
        d["bolum"] = d["bolum"].map(lx_s)
        # v1.2 sıralama (20 bilinen soruyla ölçüldü): başlık ×3, bölüm adı ve kanun adı ×1, madde metni;
        # temel kanunlara +%30, geçici/ek maddelere −%30 çarpan.
        tok = [lx.tokenize(r.kanun_adi) + lx.tokenize(r.bolum) + lx.tokenize(r.baslik) * 3 + lx.tokenize(r.metin) if m else []
               for r, m in zip(d.itertuples(), self._ara_maske)]
        self.bm25 = lx.BM25(tok)
        carp = np.ones(len(d), dtype=np.float32)
        carp[d["kanun_no"].isin(list(TEMEL_KANUNLAR)).fillna(False).to_numpy(dtype=bool)] *= 1.3
        carp[(d["tur"] != "madde").to_numpy()] *= 0.7
        self._carp = carp

    def kanunlar(self):
        """Kanun başına madde sayısı."""
        return self.df.groupby("kanun_no").agg(kanun_adi=("kanun_adi", "first"), madde=("madde_no", "size")).reset_index()

    def getir(self, kanun, madde, tur="madde"):
        """kanun: kısaltma ('TBK') ya da numara (6098). Döner: dict(bulundu, ...) - bulunamazsa nedeni."""
        no = KISALTMA.get(lx.tr_upper(str(kanun)).replace(" ", ""), None) if not str(kanun).isdigit() else int(kanun)
        if no is None:
            return {"bulundu": False, "neden": f"'{kanun}' kısaltması tanınmıyor"}
        if no in MULGA:
            return {"bulundu": False, "kanun_no": no, "neden": f"mülga: {MULGA[no]}"}
        anahtar = _anahtar(no, tur, madde)
        i = self._idx.get(anahtar)
        if i is None:
            var = bool((self.df["kanun_no"] == no).any())
            return {"bulundu": False, "kanun_no": no,
                    "neden": "madde veri setinde yok" if var else "kanun veri setinde yok"}
        return self.satir(i, anahtar)

    def satir(self, i, anahtar=None):
        """Tablodaki i. satır, getir() ile aynı biçimde."""
        r = self.df.iloc[i]
        no = _no_int(r["kanun_no"])
        anahtar = anahtar or r["anahtar"]
        return {"bulundu": True, "kanun_no": no, "kanun_adi": r["kanun_adi"], "madde_no": r["madde_no"], "tur": r["tur"],
                "baslik": r["baslik"], "metin": r["metin"], "url": r["url"], "islenmis": bool(r["islenmis"]), "bolum": r["bolum"],
                "coklu": self._adet.get(anahtar, 0) > 1, "kisa": kisa_kunye(no, r["madde_no"], r["tur"])}

    def dogrula(self, kanun_no, madde_no, tur="madde", beklenen=()):
        """getir + içerik koruması: 'beklenen' düzenli ifadelerin TÜMÜ başlık+metinde geçmelidir.
        Amaç: elle yazılmış madde eşleştirmesi gerçek metinle uyuşmuyorsa (numara kaymış, yanlış hatırlanmış) göstermemek."""
        g = self.getir(kanun_no, madde_no, tur)
        if not g["bulundu"]:
            return g
        if g["islenmis"] or not g["metin"].strip():
            return {**g, "bulundu": False, "neden": "madde metni yok (işlenmiş/boş kayıt)"}
        icerik = lx.tr_lower(f"{g['baslik']} {g['metin']}")
        eksik = [b for b in beklenen if not re.search(b, icerik)]
        if eksik:
            return {**g, "bulundu": False, "neden": f"metin beklenen içerikle uyuşmuyor ({', '.join(eksik)})"}
        return g

    # ---- anlamsal (gömme) arama: isteğe bağlı. Bağlanmazsa yalnızca BM25 kullanılır.
    emb = None
    enc_q = None

    def anlamsal_bagla(self, emb, enc_q):
        """emb: (N, d) satır sırası tabloyla AYNI gömmeler (gommeler_uret_v1.py). enc_q: sorgu -> (d,) normalize vektör."""
        if emb is None or enc_q is None or emb.shape[0] != len(self.df):
            raise ValueError(f"gömme boyutu tabloyla uyuşmuyor: {None if emb is None else emb.shape} / {len(self.df)}")
        self.emb, self.enc_q = np.asarray(emb, dtype=np.float32), enc_q

    def ara(self, sorgu, k=5, kanunlar=None):
        filtre = self.df["kanun_no"].isin(kanunlar).fillna(False).to_numpy(dtype=bool) if kanunlar else None
        s = self.bm25.skor(lx.tokenize(sorgu)) * self._carp
        if filtre is not None:
            s = np.where(filtre, s, 0.0)
        if self.emb is None:
            sira = [i for i in np.argsort(-s)[:k] if s[i] > 0]
            return [(int(i), float(s[i])) for i in sira]
        # Gömme bağlıysa YALNIZCA anlamsal sıralama: 35 bilinen soruda BM25'ten ve her ağırlıktaki karma (RRF) sıralamadan
        # iyi çıktı (anlamsal_olcum_v1.py: eski 20 soru hit@1/3/10 14/17/18, yeni 15 soru 9/11/15).
        a = (self.emb @ self.enc_q(sorgu)) * self._carp
        a = np.where(self._ara_maske.to_numpy(), a, -9.0)
        if filtre is not None:
            a = np.where(filtre, a, -9.0)
        return [(int(i), float(a[i])) for i in np.argsort(-a)[:k] if a[i] > -9]

    def kunye(self, i):
        r = self.df.iloc[i]
        on = {"ek": "Ek ", "gecici": "Geçici "}.get(r["tur"], "")
        return f"{_no_int(r['kanun_no'])} sayılı {r['kanun_adi'][:70]} {on}m. {r['madde_no']}" + (f" ({r['baslik']})" if r["baslik"] else "")

def gomme_metinleri(df):
    """Gömme için madde metinleri; arama dışı satırlar (değiştirici, işlenmiş, işlenemeyen) None."""
    maske = (~df["degistirici"].astype(bool)) & (~df["islenmis"].astype(bool)) & (df["tur"] != "islenemeyen")
    return [f"{str(r.kanun_adi)[:80]}. {r.bolum} {r.baslik}. {r.metin}" if m else None for r, m in zip(df.itertuples(), maske)]

def gomme_anahtari(df, model, uzunluk):
    """Gömme dosyası adı: md5(model | uzunluk | bölücü sürümü | madde anahtarları)[:10] -> mevzuat_emb_<anahtar>.npy"""
    import hashlib
    return hashlib.md5(f"{model}|{uzunluk}|{BOLUCU_SURUM}|".encode() + "|".join(df["anahtar"].astype(str)).encode()).hexdigest()[:10]

def selftest(verbose=True):
    def t(ad, kosul, bilgi=""): assert kosul, f"BAŞARISIZ: {ad} {bilgi}"
    anayasa = ("TÜRKİYE CUMHURİYETİ ANAYASASI\nKanun Numarası : 2709\nKabul Tarihi : 18/10/1982\n"
               "BAŞLANGIÇ\nTürkiye Cumhuriyetinin ebedi varlığını...\n"
               "BİRİNCİ KISIM\nGenel Esaslar\nI. Devletin şekli\nMadde 1 – Türkiye Devleti bir Cumhuriyettir.\n"
               "II. Cumhuriyetin nitelikleri\nMadde 2 – Türkiye Cumhuriyeti, toplumun huzuru, millî dayanışma ve adalet anlayışı içinde, "
               "insan haklarına saygılı, Atatürk milliyetçiliğine bağlı, başlangıçta belirtilen temel ilkelere dayanan, demokratik, laik ve sosyal bir hukuk Devletidir.\n"
               "Ek Madde 1 – Deneme ek madde.\nGeçici Madde 1 – Deneme geçici madde.\n")
    r = mevzuat_bol(anayasa)
    t("anayasa sayı", [x["madde_no"] for x in r] == ["1", "2", "1", "1"] and [x["tur"] for x in r] == ["madde", "madde", "ek", "gecici"])
    t("anayasa başlık", r[0]["baslik"] == "I. Devletin şekli" and r[1]["baslik"] == "II. Cumhuriyetin nitelikleri")
    t("anayasa metin temiz", r[0]["metin"] == "Türkiye Devleti bir Cumhuriyettir." and "hukuk Devletidir." in r[1]["metin"])
    m = kanun_meta(anayasa)
    t("meta", m["kanun_no"] == 2709 and m["kanun_adi"] == "TÜRKİYE CUMHURİYETİ ANAYASASI" and not m["degistirici"])
    iklim = ("İKLİM KANUNU Kanun Numarası : 7552 Kabul Tarihi : 2/7/2025 BİRİNCİ KISIM Genel Hükümler "
             "Amaç MADDE 1- (1) Bu Kanunun amacı; yeşil büyüme vizyonu doğrultusunda... MADDE 2- (1) Bu Kanun, kapsamı... "
             "Bu Kanunun 5 inci maddesi uyarınca uygulanır. Ek bent MADDE 5/A- (1) Ek bent.")
    r2 = mevzuat_bol(iklim)
    t("düz metin", [x["madde_no"] for x in r2] == ["1", "2", "5/A"] and r2[1]["metin"].endswith("5 inci maddesi uyarınca uygulanır.")
      and r2[2]["baslik"] == "Ek bent" and r2[0]["baslik"] == "Amaç", r2)
    deg = "SAĞLIKLA İLGİLİ BAZI KANUNLARDA DEĞİŞİKLİK YAPILMASINA DAİR KANUN Kanun Numarası : 7557 Kabul Tarihi : 21/7/2025 MADDE 1 ila MADDE 27- İlgili Kanunlara işlenmiştir. MADDE 28- Bu Kanun yayımı tarihinde yürürlüğe girer."
    t("değiştirici", kanun_meta(deg)["degistirici"] and mevzuat_bol(deg)[0]["islenmis"])
    t("sayılı atıf", sayili_atif_cikar("4857 sayılı İş Kanunu'nun 17. maddesi ile 6098 sayılı Türk Borçlar Kanunu’nun 344 üncü maddesi ve 2004 sayılı Kanunun 68. maddesine") ==
      [(2004, "68"), (4857, "17"), (6098, "344")])
    tbk = ("TÜRK BORÇLAR KANUNU\nKanun Numarası : 6098\nKabul Tarihi : 11/1/2011\n"
           "Kira bedelinin belirlenmesi\nMADDE 344- (1) Tarafların yenilenen kira dönemlerinde uygulanacak kira bedeline ilişkin anlaşmaları, "
           "bir önceki kira yılında tüketici fiyat endeksindeki on iki aylık ortalamalara göre değişim oranını geçmemek koşuluyla geçerlidir.\n"
           "Cezai şart\nMADDE 179- (1) Bir sözleşmenin hiç veya gereği gibi ifa edilmemesi durumu için bir ceza kararlaştırılmışsa...\n")
    kd = pd.DataFrame({"text": [anayasa, tbk, deg], "url": ["u1", "u2", "u3"]})
    md = maddeler_tablosu(kd)
    a = MevzuatArsivi(md)
    g = a.getir("TBK", "344")
    t("getir", g["bulundu"] and g["baslik"] == "Kira bedelinin belirlenmesi" and "tüketici fiyat" in g["metin"])
    t("getir anayasa", a.getir("Anayasa", "2")["bulundu"] and a.getir(2709, "1", "gecici")["metin"].startswith("Deneme geçici"))
    t("mülga", "mülga" in a.getir("BK", "125")["neden"])
    t("yok madde", a.getir("TBK", "9999")["neden"] == "madde veri setinde yok")
    t("yok kanun", a.getir("TCK", "53")["neden"] == "kanun veri setinde yok")
    s = a.ara("kira bedeli artış oranı tüketici fiyat endeksi", k=3)
    t("ara", s and a.df.iloc[s[0][0]]["madde_no"] == "344")
    t("ara değiştirici hariç", all(not a.df.iloc[i]["degistirici"] for i, _ in a.ara("yürürlüğe girer", k=5)))
    t("künye", a.kunye(s[0][0]).startswith("6098 sayılı TÜRK BORÇLAR KANUNU m. 344 (Kira"))
    # v1.1: metinden atıf, ayrıştırma, doğrulama koruması, tekrarlı anahtar
    ma = metinden_atiflar("TBK'nın 344. maddesi, TBK m. 179 ile İİK 68/a, HMK md. 297; 1 YIL 3 AY 15 GÜN; "
                          "Anayasa'nın 36. maddesi; 4857 sayılı İş Kanunu'nun 17. maddesi; 6098 sayılı Türk Borçlar Kanunu m. 182; 2018/1234 sayılı")
    t("metinden atıf", [g for g, _, _ in ma] == ["İİK 68", "Anayasa 36", "İK 17", "TBK 179", "TBK 182", "TBK 344", "HMK 297"], ma)
    t("metinden atıf tarih/esas yok", metinden_atiflar("TCK 2019/123 E. ve TBK 12.03.2020") == [])
    t("ayrıştır", atif_ayristir("TBK 344") == (6098, "344") and atif_ayristir("tbk 344") == (6098, "344")
      and atif_ayristir("4857 17") == (4857, "17") and atif_ayristir("XYZ 1") is None)
    t("kısa künye", kisa_kunye(6098, "344") == "TBK m. 344" and kisa_kunye(2709, "1", "gecici") == "Anayasa Geçici m. 1"
      and kisa_kunye(7552, "5/A") == "7552 sayılı Kanun m. 5/A")
    t("doğrula koruma", a.dogrula(6098, "344", beklenen=[r"kira"])["bulundu"] and
      "uyuşmuyor" in a.dogrula(6098, "344", beklenen=[r"ceza\s+koşul"])["neden"])
    t("doğrula işlenmiş", not a.dogrula(7557, "1")["bulundu"])
    cift = pd.DataFrame({"text": [tbk, "BAZI KANUNLARDA DEĞİŞİKLİK YAPILMASINA DAİR KANUN\nKanun Numarası : 6098\nMADDE 344- Alıntı metin.\n"],
                         "url": ["u2", "u9"]})
    a2 = MevzuatArsivi(maddeler_tablosu(cift))
    g2 = a2.getir("TBK", "344")
    t("tekrarlı anahtar asıl metin", "tüketici fiyat" in g2["metin"] and not g2["coklu"])
    # v1.2: gerçek mevzuat.gov.tr düz metin kalıpları
    duz = ("TÜRK BORÇLAR KANUNU Kanun Numarası : 6098 Kabul Tarihi : 11/1/2011 Yayımlandığı Düstur : Tertip : 5 Cilt : 50 "
           "BİRİNCİ KISIM Genel Hükümler BİRİNCİ BÖLÜM Kaynaklar BİRİNCİ AYIRIM Sözleşme A. Kurulması I. Genel olarak MADDE 1- (1) Sözleşme kurulur. "
           "E. Sınaî ve fikrî mülkiyet hakkı MADDE 427- Özel kanun hükümleri uygulanır. F. Hizmet ilişkisinin devri I. İşyerinin devri "
           "MADDE 428 İşyerinin tamamı devredildiğinde sözleşmeler geçer. II. Sözleşmenin devri MADDE 429- Devir yazılı olur. "
           "Bu durum MADDE 5 hükmüne aykırıdır. III. İşçinin özel borçları 1. İşin yapılması MADDE 463- İşçi işe başlar. "
           "2. Malzeme ve iş araçları MADDE 464\xad- Malzeme verilir; a) ilk bent, b) ikinci bent. [17] 2. Temerrüt faizi a. Cezanın belirlenmesi 2 [3] MADDE 465. - (1) Hakim belirler. "
           "Madde 466 – (Mülga: 7/5/2010-5982/24 md.) Yürürlük MADDE 467- Bu Kanun yürürlüğe girer. "
           "18/10/1982 TARİHLİ VE 6098 SAYILI KANUNA İŞLENEMEYEN HÜKÜMLER 1- 23/7/1995 tarihli ve 4121 sayılı Kanunun hükmüdür. "
           "Madde 16 – Bu Kanun yürürlüğe girer. MADDE 18 – Yürütür.")
    rd = mevzuat_bol(duz)
    asil = [(x["madde_no"], x["baslik"]) for x in rd if x["tur"] == "madde"]
    t("düz numaralar", [a for a, _ in asil] == ["1", "427", "428", "429", "463", "464", "465", "466", "467"], asil)
    t("düz başlıklar", dict(asil) == {"1": "Genel olarak", "427": "Sınaî ve fikrî mülkiyet hakkı", "428": "İşyerinin devri",
                                      "429": "Sözleşmenin devri", "463": "İşin yapılması", "464": "Malzeme ve iş araçları",
                                      "465": "Cezanın belirlenmesi", "466": "", "467": "Yürürlük"}, asil)
    t("düz gövde temiz", rd[3]["metin"] == "Devir yazılı olur. Bu durum MADDE 5 hükmüne aykırıdır." and rd[5]["metin"].endswith("b) ikinci bent.")
      and rd[7]["metin"] == "(Mülga: 7/5/2010-5982/24 md.)", [x["metin"] for x in rd])
    bol = {x["madde_no"]: x["bolum"] for x in rd if x["tur"] == "madde"}
    t("bölüm taşınır", bol["428"] == "Hizmet ilişkisinin devri" and bol["429"] == "Hizmet ilişkisinin devri"
      and bol["463"] == "İşçinin özel borçları" and bol["464"] == "İşçinin özel borçları", bol)
    t("işlenemeyen ayrı", [(x["tur"], x["madde_no"]) for x in rd if x["tur"] == "islenemeyen"] == [("islenemeyen", "16"), ("islenemeyen", "18")]
      and "İŞLENEMEYEN" not in rd[8]["metin"])
    eski_us = ("İCRA VE İFLAS KANUNU Kanun Numarası : 2004 Kabul Tarihi : 9/6/1932 BİRİNCİ BAP Teşkilat İcra daireleri: Madde 1 – Her "
               "asliye mahkemesi yanında bir icra dairesi bulunur. İflas daireleri: Madde 2 – İflas idaresi yapılır. Madde 3 (Mülga: 1/1/2000-1/1 md.) "
               "II – Temin ve yetiştirme Madde 4 – Temin edilir. 9/6/1932 TARİHLİ VE 2004 SAYILI İCRA VE İFLAS KANUNUNA İŞLENEMEYEN HÜKÜMLER "
               "1 – 4949 sayılı Kanunun 104 üncü maddesi: Madde 104- Usul yönetmelikle belirlenir.")
    re_ = mevzuat_bol(eski_us)
    t("eski üslup", [(x["tur"], x["madde_no"], x["baslik"]) for x in re_] == [("madde", "1", "İcra daireleri"), ("madde", "2", "İflas daireleri"),
      ("madde", "3", ""), ("madde", "4", "Temin ve yetiştirme"), ("islenemeyen", "104", "")]
      and re_[0]["metin"] == "Her asliye mahkemesi yanında bir icra dairesi bulunur." and "SAYILI" not in re_[3]["metin"], re_)
    t("bölüm adı at", _bolum_adini_at("Amaç, Kapsam ve Tanımlar Amaç") == "Amaç" and _bolum_adini_at("Genel Hükümler Amaç") == "Amaç"
      and _bolum_adini_at("Görev Görevin belirlenmesi ve niteliği") == "Görevin belirlenmesi ve niteliği")
    ayni = pd.DataFrame({"text": ["BAZI DÜZENLEMELER HAKKINDA KANUN Kanun Numarası : 657 Madde 1 – Eski kanun.",
                                  "DEVLET MEMURLARI KANUNU Kanun Numarası : 657 Kapsam Madde 1 – Bu Kanun memurlara uygulanır. Amaç Madde 2 – Amaç."],
                         "url": ["a", "b"]})
    g6 = MevzuatArsivi(maddeler_tablosu(ayni)).getir(657, "1")
    t("aynı numara", g6["kanun_adi"] == "DEVLET MEMURLARI KANUNU" and g6["coklu"])
    # v1.0 tablosu: kanun no okunamayan bir kanun sütunu float yapar; anahtarlar yine çalışmalı
    eski = maddeler_tablosu(pd.DataFrame({"text": [tbk, "ADSIZ YÖNETMELİK\nMADDE 1- Deneme.\n"], "url": ["u2", "u7"]}))
    eski["kanun_no"] = eski["kanun_no"].astype(float)
    eski["anahtar"] = eski.apply(lambda x: f"{x['kanun_no']}|{x['tur']}|{x['madde_no']}", axis=1)   # v1.0 biçimi: '6098.0|madde|344'
    a3 = MevzuatArsivi(eski)
    t("float kanun no", a3.getir("TBK", "344")["bulundu"] and a3.getir("TBK", "344")["kanun_no"] == 6098
      and a3.kunye(0).startswith("6098 sayılı") and kisa_kunye(6098.0, "1") == "TBK m. 1")
    t("satır", a3.satir(0)["kisa"] == "TBK m. 344")
    # anlamsal bağlama (sahte kodlayıcı): sözcük eşleşmesi olmayan sorgu yalnızca anlamsal yoldan bulunur
    a4 = MevzuatArsivi(md)
    enc = lx.stub_encoder(64)
    gm = gomme_metinleri(a4.df)
    E4 = np.vstack([enc([x])[0] if x else np.zeros(64, dtype=np.float32) for x in gm])
    a4.anlamsal_bagla(E4, lambda q: enc([q])[0])
    hedef = a4.df.index[(a4.df["kanun_no"] == 6098) & (a4.df["madde_no"] == "344")][0]
    t("anlamsal bağla", a4.ara(gm[hedef], k=3)[0][0] == hedef)
    t("anlamsal filtre", all(a4.df["kanun_no"].iat[i] == 2709 for i, _ in a4.ara("kira bedeli", k=5, kanunlar=[2709])))
    t("gömme anahtarı", len(gomme_anahtari(a4.df, "m", 256)) == 10 and gomme_anahtari(a4.df, "m", 256) != gomme_anahtari(a4.df, "m2", 256))
    try:
        a4.anlamsal_bagla(E4[:2], lambda q: enc([q])[0]); t("boyut koruması", False)
    except ValueError:
        pass
    if verbose:
        print(f"lexagent_mevzuat {MEVZUAT_SURUM}: selftest GEÇTİ")
    return True

if __name__ == "__main__":
    selftest()