"""lexagent_core.py - EmsalAI çekirdek işlevleri (v1.0)
Bağımlılık: yalnızca numpy. Hepsi `selftest()` ile doğrulanır."""
import re, math
from collections import Counter, defaultdict
import numpy as np

SURUM = "1.4"

# ============================ Türkçe metin ============================
def tr_lower(s):
    # İ->i, I->ı (Python'un lower() işlevi bunu yanlış yapar)
    return s.replace("İ", "i").replace("I", "ı").lower()

def tr_upper(s):
    return s.replace("i", "İ").replace("ı", "I").upper()

# ============================ Sonuç çıkarıcı (v3) ============================
# (etiket, desen, kademe): guclu = asıl sonuç | zayif = RED, KALDIRMA (alt mahkeme kararı anlatılırken de geçer) | yan = idari/ek hüküm
KURALLAR = [
    ("DUZELTEREK_ONAMA", r"düzeltilerek\s+onanmasına|düzelterek\s+onanmasına",       "guclu"),
    ("ONAMA",            r"onanmasına",                                               "guclu"),
    ("BOZMA",            r"bozulmasına",                                              "guclu"),
    ("GERI_CEVIRME",     r"geri\s+çevrilmesine",                                      "guclu"),
    ("IADE",             r"(?:mahalline|mahkemesine|dairesine|merciine)\s+iadesine",  "guclu"),
    ("KALDIRMA",         r"kaldırılmasına",                                           "zayif"),
    ("TAHLIYE_RED",      r"tahliye\s+talebinin\s+reddine",                            "yan"),
    ("RED",              r"reddine",                                                  "zayif"),
    ("GONDERME",         r"gönderilmesine",                                           "yan"),
    ("TEVDI",            r"tevdi\w*",                                                 "yan"),
    ("KARAR_YER_YOK",    r"yer\s+olmadığına",                                         "yan"),
]
KADEMELER = ("guclu", "zayif", "yan")
_KURAL_RE = [(e, re.compile(d), k) for e, d, k in KURALLAR]

MUHALEFET = re.compile(
    r"karşı\s+oy|muhalefet\s+(?:şerhi|gerekçesi|yazısı)|katılmıyorum|katılamıyoruz|çoğunlu\w*\s+görüş")
KARAR_VERILDI = re.compile(r"karar\s+verildi")

def ana_karar_kismi(t):
    """t: tr_lower'dan geçmiş metin -> (muhalefetsiz metin, muhalefet kesildi mi)"""
    m = MUHALEFET.search(t)
    if not m:
        return t, False
    onceki = list(KARAR_VERILDI.finditer(t, 0, m.start()))
    if onceki:
        return t[:onceki[-1].end()], True
    return t, False

def _etiketle(t):
    en_iyi = {}
    for sira, (etiket, rx, kademe) in enumerate(_KURAL_RE):
        for m in rx.finditer(t):
            if m.end() not in en_iyi or sira < en_iyi[m.end()][0]:
                en_iyi[m.end()] = (sira, etiket, kademe)
    for kademe in KADEMELER:
        havuz = {k: v for k, v in en_iyi.items() if v[2] == kademe}
        if havuz:
            return havuz[max(havuz)][1], sorted({v[1] for v in havuz.values()})
    return "BULUNAMADI", []

def sonuc_cikar(text, kuyruk=1500):
    """Döner: (etiket, farklı_etiketler, muhalefet_kesildi)"""
    t_tam = tr_lower(text)
    t_kesik, kesildi = ana_karar_kismi(t_tam)
    etiket, farkli = _etiketle(t_kesik[-kuyruk:])
    if kesildi and etiket == "BULUNAMADI":
        etiket, farkli = _etiketle(t_tam[-kuyruk:])
        kesildi = False
    return etiket, farkli, kesildi

# ============================ Künye / metadata ============================
_SUC_RE = re.compile(r"\bSUÇ\s*:\s*([^\n]+)")
_HUKUM_RE = re.compile(r"\bHÜKÜM\s*:\s*([^\n]+)")

def baslik_meta(text, n=900):
    """Ceza kararlarının başlığından suç türü ve ALT MAHKEMENİN hükmü (Yargıtay'ın sonucu değildir)."""
    head = text[:n]
    s, h = _SUC_RE.search(head), _HUKUM_RE.search(head)
    return {"suc": s.group(1).strip()[:120] if s else None,
            "alt_hukum": h.group(1).strip()[:80] if h else None}

_ABBR = r"(TCK|CMK|HMK|TBK|TTK|TMK|İİK|CMUK|HUMK|İYUK|FSEK|BK|MK)"
_ATIF_RE = re.compile(r"\b" + _ABBR + r"(?:['’]\w{1,4})?\s+(\d{1,4})\b")
_ATIF_SORGU_RE = re.compile(r"\b" + _ABBR + r"\s*(?:M\.?|MADDE)?\s*(\d{1,4})\b")

def atif_cikar(text, sorgu_modu=False):
    """Kanun maddesi atıfları: ['CMK 304', 'TCK 53', ...]"""
    if sorgu_modu:
        return sorted({f"{a} {n}" for a, n in _ATIF_SORGU_RE.findall(tr_upper(text))})
    return sorted({f"{a} {n}" for a, n in _ATIF_RE.findall(text)})

def atif_tokenlari(atiflar):
    return [a.lower().replace(" ", "").replace("i̇", "i") for a in atiflar]

# ============================ Arama metni ============================
def retrieval_metni(text, maks=1800):
    """Arama için metin: karar sonucunu söyleyen satır ve sonrası ATILIR (sonuç sızıntısını önlemek için),
    başlık gürültüsü temizlenir. Sonuç, ayrıca sonuc_cikar() ile metadata olarak tutulur."""
    t = text.replace('"İçtihat Metni"', " ")
    tl = tr_lower(t)
    cut = len(t)
    if len(tl) == len(t):
        kesik, _ = ana_karar_kismi(tl)
        bas = max(0, len(kesik) - 1500)
        pos = [m.start() + bas for e, rx, k in _KURAL_RE if k != "yan"
               for m in [rx.search(kesik[bas:])] if m]
        if pos:
            p = min(pos)
            aday = max(t.rfind("\n", 0, p), t.rfind(". ", 0, p) + 1)
            cut = aday if aday > 0 else p
    head = t[:cut]
    if len(head.strip()) < 40:
        head = t
    head = re.sub(r"\s+", " ", head).strip()
    return head[:maks]

# ============================ Etiketleme sayfası alanları ============================
_CUMLE_BASI = re.compile(r"(?<=[.;:!?])\s+(?=[A-ZÇĞİÖŞÜ0-9\"“(])|\n+")
_SONUC_BASLIK = re.compile(r"(?:^|\s)(?:sonuç|hüküm|karar)\s*:|açıklanan\s+nedenlerle|yukarıda\s+açıklanan")

def _cumle_basindan(t, tarama=500):
    """Yarım başlayan metni ilk cümle başından (ya da en az ilk tam sözcükten) başlatır."""
    t = t.lstrip()
    m = _CUMLE_BASI.search(t[:tarama])
    if m:
        return t[m.end():].lstrip()
    i = t.find(" ")
    return t[i + 1:] if 0 <= i < 40 else t

def _sozcuk_sonunda_kes(t, n):
    if len(t) <= n:
        return t
    k = t[:n]
    i = k.rfind(" ")
    return (k[:i] if i > n * 0.8 else k).rstrip() + " ..."

def etiket_alani(text, n_konu=700, n_son=2000):
    """Elle etiketleme için okunabilir iki alan döndürür:
      konu       : kararın başı (davanın/suçun konusu), sözcük sonunda kesilir
      karar_sonu : sonuç bölümü; 'SONUÇ:/HÜKÜM:/KARAR:/Açıklanan nedenlerle' işaretinden, yoksa cümle başından başlar."""
    t = text.replace('"İçtihat Metni"', " ")
    t = re.sub(r"[ \t]+", " ", t)
    konu = _sozcuk_sonunda_kes(re.sub(r"\s+", " ", t[:n_konu * 2]).strip(), n_konu)
    tl = tr_lower(t)
    pencere = max(0, len(t) - n_son)
    if len(tl) == len(t):
        m = _SONUC_BASLIK.search(tl, pencere)
        son = t[m.start():].lstrip() if m else _cumle_basindan(t[pencere:])
    else:
        son = _cumle_basindan(t[pencere:])
    son = re.sub(r"\s*\n\s*", " ", son).strip()
    return {"konu": konu, "karar_sonu": son}

# ============================ Tokenizasyon ve BM25 ============================
_STOP = set("ve veya ile bir bu şu o için de da ki mi ise olan olarak gibi daha en çok her ya ama ancak göre "
            "üzere nedeniyle sonra önce hakkında ise ile dahi ayrıca ancak olup olduğu edilen edilmesi".split())

def tokenize(text, stem=5):
    out = []
    for w in re.findall(r"[a-zçğıöşü0-9]+", tr_lower(text)):
        if w in _STOP or len(w) < 2:
            continue
        out.append(w if w.isdigit() else w[:stem])   # kaba Türkçe kök: ilk 5 harf
    return out

class BM25:
    def __init__(self, docs_tokens, k1=1.5, b=0.75):
        self.k1, self.b, self.N = k1, b, len(docs_tokens)
        self.dl = np.array([len(d) for d in docs_tokens], dtype=np.float32)
        self.avgdl = float(self.dl.mean()) if self.N else 1.0
        self.post = defaultdict(list)
        for i, d in enumerate(docs_tokens):
            for term, tf in Counter(d).items():
                self.post[term].append((i, tf))
        self.idf = {t: math.log(1 + (self.N - len(p) + 0.5) / (len(p) + 0.5)) for t, p in self.post.items()}
        # v1.4: terim başına (belge indeksleri, ağırlıklar) bir kez hesaplanır; sorgu başına Python döngüsü yok (aynı skorlar, çok daha hızlı)
        self._dizi = {}
        for term, p in self.post.items():
            idx = np.fromiter((i for i, _ in p), dtype=np.int64, count=len(p))
            tf = np.fromiter((f for _, f in p), dtype=np.float32, count=len(p))
            w = self.idf[term] * tf * (self.k1 + 1) / (tf + self.k1 * (1 - self.b + self.b * self.dl[idx] / self.avgdl))
            self._dizi[term] = (idx, w.astype(np.float32))
        self.post = None                          # bellek: liste hâli artık gerekmiyor

    def skor(self, q_tokens):
        s = np.zeros(self.N, dtype=np.float32)
        for term in set(q_tokens):
            d = self._dizi.get(term)
            if d is not None:
                s[d[0]] += d[1]
        return s

# ============================ Hibrit arama ============================
def rrf(sira_listeleri, k=60):
    """Reciprocal Rank Fusion: skor ölçeği gerektirmez. -> [(doc, skor)] azalan"""
    sk = defaultdict(float)
    for liste in sira_listeleri:
        for r, d in enumerate(liste):
            sk[int(d)] += 1.0 / (k + r + 1)
    return sorted(sk.items(), key=lambda x: -x[1])

def stub_encoder(dim=256):
    """Gerçek model yüklenemezse yedek: sözcük özetleme (hashing). Anlamsal DEĞİL, sözcüksel benzerlik."""
    def enc(metinler):
        tek = isinstance(metinler, str)
        if tek:
            metinler = [metinler]
        M = np.zeros((len(metinler), dim), dtype=np.float32)
        for i, m in enumerate(metinler):
            for tok in tokenize(m):
                M[i, hash_kararli(tok) % dim] += 1.0
        n = np.linalg.norm(M, axis=1, keepdims=True)
        M = M / np.maximum(n, 1e-9)
        return M[0] if tek else M
    return enc

def hash_kararli(s):
    h = 2166136261
    for ch in s.encode("utf-8"):
        h = ((h ^ ch) * 16777619) & 0xFFFFFFFF
    return h

class Arama:
    def __init__(self, tokens, emb, encode_query):
        self.bm25 = BM25(tokens)
        self.emb = emb
        self.encode_query = encode_query
        self.N = len(tokens)

    def ara(self, sorgu, k=30, haric=(), havuz=200):
        qt = tokenize(sorgu) + atif_tokenlari(atif_cikar(sorgu, sorgu_modu=True))
        bm = self.bm25.skor(qt)
        de = self.emb @ self.encode_query(sorgu)
        for h in haric:
            bm[h] = -1.0
            de[h] = -1e9
        r_bm = [i for i in np.argsort(-bm)[:havuz] if bm[i] > 0]
        r_de = list(np.argsort(-de)[:havuz])
        return rrf([r_bm, r_de])[:k]            # [(doc_idx, rrf_skor)]

# ============================ İstatistik / olasılık ============================
def wilson(k, n, z=1.96):
    """Wilson güven aralığı: küçük örneklemde dürüst belirsizlik."""
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    m = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, m - h), min(1.0, m + h))

ONAMA_GRUBU = ("ONAMA", "DUZELTEREK_ONAMA")

def olasilik_raporu(komsular, min_n=20):
    """komsular: [(sonuc, karma_mi), ...] benzer kararların sonuçları.
    Yalnızca ESASA İLİŞKİN (onama/bozma) ve KARMA olmayan kararlar olasılığa girer; usul kararları ayrı sayılır."""
    karma = sum(1 for s, k in komsular if k)
    esas = [s for s, k in komsular if not k and (s in ONAMA_GRUBU or s == "BOZMA")]
    n = len(esas)
    onama = sum(1 for s in esas if s in ONAMA_GRUBU)
    bozma = n - onama
    r = {"toplam_komsu": len(komsular), "esas_n": n, "karma": karma,
         "usul_diger": len(komsular) - n - karma, "yeterli": n >= min_n}
    r["onama"] = {"adet": onama, "oran": onama / n if n else None, "aralik": wilson(onama, n)}
    r["bozma"] = {"adet": bozma, "oran": bozma / n if n else None, "aralik": wilson(bozma, n)}
    if not r["yeterli"]:
        r["uyari"] = f"Yeterli emsal yok (esasa ilişkin {n} karar, asgari {min_n}). Oran gösterilmemelidir."
    return r

def olasilik_metni(r):
    if not r["yeterli"]:
        return r["uyari"]
    o, b = r["onama"], r["bozma"]
    return (f"Benzer {r['esas_n']} esasa ilişkin karardan {o['adet']} onama (%{o['oran']*100:.0f}, "
            f"%95 aralık %{o['aralik'][0]*100:.0f}-%{o['aralik'][1]*100:.0f}), {b['adet']} bozma. "
            f"Ayrıca {r['usul_diger']} usul/diğer ve {r['karma']} karma karar hesaba katılmadı. "
            f"Bu, kesin sonuç değil, geçmiş kararlara dayalı bir ön değerlendirmedir.")

# ============================ Değerlendirme ============================
def auc(skorlar, y):
    """ROC-AUC (Mann-Whitney, eşitlikler ortalama sıra). 0.5 = bilgi yok, 1.0 = mükemmel sıralama."""
    s = np.asarray(skorlar, dtype=float); y = np.asarray(y, dtype=int)
    n1 = int(y.sum()); n0 = len(y) - n1
    if n1 == 0 or n0 == 0:
        return None
    sira = np.argsort(s, kind="mergesort"); sr = s[sira]
    ranks = np.empty(len(s)); i = 0
    while i < len(s):
        j = i
        while j + 1 < len(s) and sr[j + 1] == sr[i]:
            j += 1
        ranks[sira[i:j + 1]] = (i + j) / 2 + 1
        i = j + 1
    return float((ranks[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))

def loo_degerlendir(arama, idx_listesi, sorgular, sonuclar, karmalar, anahtarlar, k=30, min_n=5, gruplar=None):
    """Her örnek için kendisini ve aynı davanın kararlarını dışlayıp en benzer k karara bakar.
    Ölçüler (onama=1 / bozma=0):
      dogruluk  : komşu çoğunluğu ile gerçek sonuç
      auc       : komşuların onama oranının gerçek sonucu SIRALAMA gücü (0.5 = bilgi yok)
      grup_auc  : yalnızca grubun (örn. dairenin) onama oranını kullanan taban çizgisi
      brier     : (tahmin edilen olasılık - gerçek)^2 ortalaması; küçük iyi. taban_brier: hep havuz ortalaması."""
    esas = lambda j: (not karmalar[j]) and (sonuclar[j] in ONAMA_GRUBU or sonuclar[j] == "BOZMA")
    yj = lambda j: 1 if sonuclar[j] in ONAMA_GRUBU else 0
    havuz = [j for j in range(len(sonuclar)) if esas(j)]
    pbar = sum(yj(j) for j in havuz) / len(havuz) if havuz else 0.5
    taban_sinif = "ONAMA" if pbar >= 0.5 else "BOZMA"
    grup_oran = {}
    if gruplar is not None:
        tmp = defaultdict(lambda: [0, 0])
        for j in havuz:
            tmp[gruplar[j]][0] += yj(j); tmp[gruplar[j]][1] += 1
        grup_oran = {g: a / b for g, (a, b) in tmp.items()}
    P, PG, Y = [], [], []
    dogru = taban = 0
    for i, q in zip(idx_listesi, sorgular):
        if not esas(i):
            continue
        haric = [j for j in range(arama.N) if anahtarlar[j] == anahtarlar[i]]
        kom = [(sonuclar[d], karmalar[d]) for d, _ in arama.ara(q, k=k, haric=haric)]
        r = olasilik_raporu(kom, min_n=min_n)
        if not r["yeterli"]:
            continue
        p = r["onama"]["oran"]; y = yj(i)
        P.append(p); Y.append(y)
        PG.append(grup_oran.get(gruplar[i], pbar) if gruplar is not None else pbar)
        dogru += ((1 if r["onama"]["adet"] >= r["bozma"]["adet"] else 0) == y)
        taban += ((1 if taban_sinif == "ONAMA" else 0) == y)
    n = len(Y)
    f = lambda v: None if not n else v
    return {"degerlendirilen": n, "taban_sinif": taban_sinif,
            "dogruluk": f(dogru / n if n else None), "taban_dogruluk": f(taban / n if n else None),
            "auc": auc(P, Y), "grup_auc": auc(PG, Y) if gruplar is not None else None,
            "brier": f(float(np.mean((np.array(P) - np.array(Y)) ** 2)) if n else None),
            "taban_brier": f(float(np.mean((pbar - np.array(Y)) ** 2)) if n else None)}

def etiket_dogrulugu(tahminler, gercekler):
    """Elle etiketlenmiş kararlara karşı çıkarıcı doğruluğu. KARMA/DIGER gerçek etiketleri dışarıda bırakılır."""
    ok = tot = 0
    hatalar = []
    for i, (t, g) in enumerate(zip(tahminler, gercekler)):
        g = str(g).strip().upper()
        if g in ("", "NAN", "KARMA", "DIGER"):
            continue
        tot += 1
        if t == g:
            ok += 1
        else:
            hatalar.append((i, t, g))
    return {"n": tot, "dogruluk": ok / tot if tot else None, "hatalar": hatalar}

# ============================ Kendi kendini test ============================
def selftest(verbose=True):
    def t(ad, kosul):
        assert kosul, "BAŞARISIZ: " + ad
    # --- Türkçe
    t("tr_lower", tr_lower("ONANMASINA İŞÇİ") == "onanmasına işçi")
    t("tr_upper", tr_upper("tck 53 işçi") == "TCK 53 İŞÇİ")
    # --- sonuç çıkarıcı (gerçek karar sonlarından)
    S = [
     ("ONAMA", False, "...TEMYİZ DAVASININ ESASTAN REDDİYLE HÜKMÜN ONANMASINA, 22/12/2021 tarihinde oy birliğiyle karar verildi."),
     ("BOZMA", False, "1-) temyiz talebinin REDDİNE, 2-) hükmün diğer yönler incelenmeksizin BOZULMASINA, 28/12/2021 tarihinde oy birliği ile karar verildi."),
     ("GERI_CEVIRME", False, "dosyanın ... 11. Hukuk Dairesine GERİ ÇEVRİLMESİNE, 08/12/2021 tarihinde oybirliğiyle karar verildi."),
     ("DUZELTEREK_ONAMA", False, "hükmün DÜZELTİLEREK ONANMASINA, 01/02/2021 tarihinde oy çokluğuyla karar verildi."),
     ("KALDIRMA", False, "YETKİSİZLİK kararının KALDIRILMASINA, dosyanın mahalline gönderilmesi için Başsavcılığa TEVDİNE 16/12/2021 tarihinde oy birliğiyle karar verildi."),
     ("GONDERME", False, "dosyanın YARGITAY 10. HUKUK DAİRESİNE GÖNDERİLMESİNE,\nKarar düzeltme yolu kapalı olmak üzere 07.12.2021 tarihinde oy çokluğu ile kesin olarak karar verildi."),
     ("BOZMA", False, "SUÇ : 6136 sayılı Kanuna muhalefet\nHÜKÜM : Beraat\n\nYasaya aykırı, hükmün BOZULMASINA, 27.12.2021 tarihinde oy birliğiyle karar verildi."),
     ("ONAMA", False, "SUÇ : 6136 sayılı Yasaya muhalefet\n\nYerinde görülmeyen temyiz itirazlarının reddiyle hükümlerin ONANMASINA, 27.12.2021 tarihinde oy birliğiyle karar verildi."),
     ("TEVDI", False, "EK TEBLİĞNAME düzenlenmesi için dosyanın Başsavcılığı'na TEVDİİNE, 08.12.2021 gününde oy birliğiyle karar verildi."),
     ("RED", False, "...karar düzeltme isteğinin REDDİNE, yeniden harç alınmasına yer olmadığına\nve takdiren 490,00 TL para cezasının alınarak Hazineye gelir kaydedilmesine, 08.12.2021 gününde oy birliğiyle karar verildi."),
     ("ONAMA", False, "hükmün ONANMASINA, Hazineden harç alınmasına yer olmadığına, 14/12/2021 tarihinde kesin olmak üzere oybirliğiyle karar verildi."),
     ("RED", False, "1- itirazının REDDİNE,\n2- Dosyanın Başsavcılığa TEVDİ EDİLMESİNE, 14.12.2021 tarihinde yapılan müzakerede oy birliğiyle karar verildi."),
     ("BOZMA", False, "...BOZULMASINA, sanık hakkındaki tahliye talebinin reddine, dosyanın Mahkemesine gönderilmesine, 07/12/2021 tarihinde oy birliği ile karar verildi."),
     ("IADE", False, "dosyanın bölge adliye mahkemesine İADESİNE, oy birliğiyle karar verildi. 29.12.2021 (Salı)"),
     ("IADE", False, "dosyanın incelenmeksizin mahalline İADESİNE, 08.12.2021 tarihinde oy birliğiyle karar verildi."),
     ("KARAR_YER_YOK", False, "tebliğnameye aykırı olarak, KARAR VERMEYE YER OLMADIĞINA, 07/12/2021 tarihinde oy birliğiyle karar verildi."),
     ("ONAMA", False, "hükmün ONANMASINA, peşin harcın temyiz edene iadesine, 10.12.2021 tarihinde oy birliğiyle karar verildi."),
     ("ONAMA", False, "Önceki hüküm için 01.01.2020 tarihinde karar verildi. Çoğunluk görüşü şöyle: eleştirilerek ONANMASINA,\n5- Dosyanın TEVDİ EDİLMESİNE, 23.12.2021 tarihinde yapılan müzakerede oy çokluğuyla karar verildi."),
     ("ONAMA", True, "...hükmün ONANMASINA, 07/12/2021 tarihinde oy çokluğuyla karar verildi.\n\nKARŞI OY\nSayın çoğunluğun görüşüne katılmıyorum, BOZULMASINA."),
     ("ONAMA", True, "...hükmün ONANMASINA, 07/12/2021 tarihinde oy çokluğuyla karar verildi.\n\nBen hükmün BOZULMASINA karar verilmesi düşüncesinde olduğumdan çoğunluğun görüşüne katılmıyorum."),
     ("RED", False, "Bölge Adliye Mahkemesince istinaf başvurusunun kabulü ile ilk derece mahkemesi kararının kaldırılmasına karar verilmiştir. ... 366. ve 352. maddeleri uyarınca Davalı vekilinin temyiz dilekçesinin miktardan REDDİNE, Dosyanın İlk Derece Mahkemesine, kararın bir örneğinin kararı veren Bölge Adliye Mahkemesine gönderilmesine, 04.07.2023 tarihinde oy birliğiyle karar verildi."),
     ("ONAMA", False, "ilk derece mahkemesi kararının kaldırılmasına karar verilmiş, yeniden hüküm kurulmuştur. ... hükmün ONANMASINA, 04.07.2023 tarihinde oy birliğiyle karar verildi."),
     ("GONDERME", False, "temyiz incelemesi Yargıtay 4. Hukuk Dairesinin görevi cümlesinden bulunmakla gereği için dosyanın anılan daireye GÖNDERİLMESİNE, 30.3.2010 gününde oybirliği ile karar verildi."),
     ("BULUNAMADI", False, "Bu metinde sonuç ifadesi yok."),
    ]
    for beklenen, muh, metin in S:
        s, f, m = sonuc_cikar(metin)
        t(f"sonuç {beklenen} (bulunan {s}) :: {metin[-60:]}", s == beklenen and m == muh)
    # --- künye
    bm = baslik_meta('4. Ceza Dairesi 2019/7510 E.\n\n"İçtihat Metni"MAHKEMESİ :Asliye Ceza Mahkemesi\nSUÇ : Silahla tehdit\nHÜKÜM : Mahkumiyet\n\nKARAR')
    t("baslik_meta", bm == {"suc": "Silahla tehdit", "alt_hukum": "Mahkumiyet"})
    t("baslik_meta yok", baslik_meta("11. Hukuk Dairesi karar metni") == {"suc": None, "alt_hukum": None})
    # --- atıf
    t("atıf1", atif_cikar("TCK'nın 43/2. maddesi ile 5271 sayılı CMK’nin 231/12. maddesi") == ["CMK 231", "TCK 43"])
    t("atıf2", atif_cikar("HMK’nın 366. madde yollamasıyla HMK'nın 344.madde, CMUK'nun 321. maddesi") == ["CMUK 321", "HMK 344", "HMK 366"])
    t("atıf3", atif_cikar("Bu metinde atıf yok") == [])
    t("atıf sorgu", atif_cikar("tck 53. madde ve cmk m.231", sorgu_modu=True) == ["CMK 231", "TCK 53"])
    t("atıf token", atif_tokenlari(["TCK 53"]) == ["tck53"])
    # --- arama metni: sonuç satırı atılmalı
    m1 = 'Mahkeme : Ağır Ceza\nSanığın savunması alınmadan mahkumiyet kurulması savunma hakkının kısıtlanması,\nKanuna aykırı, hükmün BOZULMASINA, 28/12/2021 tarihinde oy birliği ile karar verildi.'
    r1 = retrieval_metni(m1)
    t("ret_metni sızıntı yok", "bozulmasına" not in tr_lower(r1) and "savunma hakkının" in r1)
    t("ret_metni boş değil", len(retrieval_metni("ONANMASINA karar verildi.")) > 0)
    # --- etiketleme alanları: sonuç bölümü yarım başlamamalı
    uzun = ("Taraflar arasındaki dava hakkında inceleme yapıldı. " * 80) + "\nSONUÇ: Yukarıda açıklanan nedenle dosyanın Yargıtay 21. Hukuk Dairesi'ne GÖNDERİLMESİNE, 10.03.2015 tarihinde oybirliğiyle karar verildi."
    ea = etiket_alani(uzun, n_son=300)
    t("etiket sonuç başlığı", ea["karar_sonu"].startswith("SONUÇ:") and "GÖNDERİLMESİNE" in ea["karar_sonu"])
    t("etiket konu", ea["konu"].startswith("Taraflar arasındaki") and len(ea["konu"]) <= 710)
    yarim = ("A" * 10 + " ") * 5 + "Davacı vekili davayı açmıştır. Mahkemece verilen karar davalı tarafça temyiz edilmiştir. Yerinde görülmeyen itirazların reddiyle hükmün ONANMASINA, 22/12/2021 tarihinde oy birliğiyle karar verildi."
    ea2 = etiket_alani("x" * 300 + " yarım kalan sözcük ve cümle devam ediyor. Yeni cümle burada başlar ve devam eder. " + yarim, n_son=150)
    t("etiket yarım değil", ea2["karar_sonu"][:1].isupper() or ea2["karar_sonu"][:1].isdigit())
    t("etiket sonuç korunuyor", "ONANMASINA" in ea2["karar_sonu"])
    t("etiket kısa metin", etiket_alani("Kısa karar. ONANMASINA, karar verildi.")["karar_sonu"].endswith("karar verildi."))
    # --- tokenizasyon / BM25
    t("tokenize", tokenize("İşçinin kıdem tazminatı ve ihbar") == ["işçin", "kıdem", "tazmi", "ihbar"])
    docs = ["işçinin kıdem tazminatı alacağı", "tapu iptali ve tescil davası", "kasten öldürme suçu sanık"]
    bm = BM25([tokenize(d) for d in docs])
    sk = bm.skor(tokenize("kıdem tazminatı"))
    t("bm25 doğru belge", int(np.argmax(sk)) == 0 and sk[1] == 0)
    # --- RRF
    r = rrf([[3, 1, 2], [1, 3, 4]])
    t("rrf", [d for d, _ in r][:2] == [1, 3] or [d for d, _ in r][:2] == [3, 1])
    t("rrf içerik", {d for d, _ in r} == {1, 2, 3, 4})
    # --- Wilson
    lo, hi = wilson(5, 10)
    t("wilson", abs(lo - 0.237) < 0.005 and abs(hi - 0.763) < 0.005)
    t("wilson n=0", wilson(0, 0) == (0.0, 1.0))
    # --- olasılık raporu
    k1 = [("ONAMA", False)] * 14 + [("DUZELTEREK_ONAMA", False)] * 3 + [("BOZMA", False)] * 8 + [("IADE", False)] * 2 + [("ONAMA", True)] * 3
    rp = olasilik_raporu(k1, min_n=20)
    t("olasılık sayıları", rp["esas_n"] == 25 and rp["onama"]["adet"] == 17 and rp["bozma"]["adet"] == 8 and rp["karma"] == 3 and rp["usul_diger"] == 2)
    t("olasılık yeterli", rp["yeterli"] and "17 onama" in olasilik_metni(rp))
    rp2 = olasilik_raporu(k1[:10], min_n=20)
    t("olasılık yetersiz", (not rp2["yeterli"]) and "Yeterli emsal yok" in olasilik_metni(rp2))
    # --- hibrit arama (yedek kodlayıcıyla)
    metinler = ["işçinin kıdem tazminatı alacağı ve ihbar tazminatı", "kıdem tazminatı işçi alacağı davası",
                "tapu iptali ve tescil davası arsa", "kasten öldürme suçu sanık beraat", "ortaklığın giderilmesi taşınmaz satış",
                "işçi işe iade davası geçersiz fesih"]
    enc = stub_encoder(128)
    emb = enc(metinler)
    ar = Arama([tokenize(m) for m in metinler], emb, enc)
    ilk = ar.ara("işçi kıdem tazminatı", k=3)
    t("arama ilk iki", {ilk[0][0], ilk[1][0]} == {0, 1})
    ilk2 = ar.ara("işçi kıdem tazminatı", k=3, haric=[0])
    t("arama hariç", all(d != 0 for d, _ in ilk2))
    t("arama madde atfı", ar.ara("tapu iptali", k=1)[0][0] == 2)
    # --- AUC
    t("auc mükemmel", auc([0.9, 0.8, 0.2, 0.1], [1, 1, 0, 0]) == 1.0)
    t("auc ters", auc([0.1, 0.2, 0.8, 0.9], [1, 1, 0, 0]) == 0.0)
    t("auc eşit", abs(auc([0.5, 0.5, 0.5, 0.5], [1, 0, 1, 0]) - 0.5) < 1e-9)
    t("auc tek sınıf", auc([0.5, 0.6], [1, 1]) is None)
    # --- LOO: iki ayrı küme, küme içi tutarlı sonuç
    N = 40
    mt, snc, km, kk = [], [], [], []
    for i in range(N):
        if i % 2 == 0:
            mt.append(f"işçi kıdem tazminatı alacağı dosya{i}"); snc.append("ONAMA")
        else:
            mt.append(f"tapu iptal tescil arsa dosya{i}"); snc.append("BOZMA")
        km.append(False); kk.append(("2021", i))
    enc2 = stub_encoder(128); emb2 = enc2(mt)
    ar2 = Arama([tokenize(m) for m in mt], emb2, enc2)
    ev = loo_degerlendir(ar2, list(range(N)), mt, snc, km, kk, k=10, min_n=5, gruplar=["D"] * N)
    t("loo sayı", ev["degerlendirilen"] == N)
    t("loo doğruluk", ev["dogruluk"] == 1.0 and abs(ev["taban_dogruluk"] - 0.5) < 1e-9)
    t("loo auc", ev["auc"] == 1.0 and abs(ev["grup_auc"] - 0.5) < 1e-9)
    t("loo brier", ev["brier"] < 0.05 and abs(ev["taban_brier"] - 0.25) < 1e-9)
    # gürültü kümesi: komşuluk sonucu AÇIKLAMIYOR -> auc ~0.5 civarı olmalı
    rng_ = np.random.RandomState(0)
    snc2 = ["ONAMA" if rng_.rand() < 0.6 else "BOZMA" for _ in range(N)]
    ev2 = loo_degerlendir(ar2, list(range(N)), mt, snc2, km, kk, k=10, min_n=5)
    t("loo gürültü", ev2["auc"] is not None and 0.2 < ev2["auc"] < 0.8)
    # --- etiket doğruluğu
    ed = etiket_dogrulugu(["ONAMA", "BOZMA", "RED", "ONAMA"], ["ONAMA", "ONAMA", "KARMA", "ONAMA"])
    t("etiket doğruluğu", ed["n"] == 3 and abs(ed["dogruluk"] - 2 / 3) < 1e-9 and ed["hatalar"] == [(1, "BOZMA", "ONAMA")])
    if verbose:
        print(f"lexagent_core {SURUM}: selftest GEÇTİ ({len(S)} sonuç testi + modül testleri)")
    return True

if __name__ == "__main__":
    selftest()