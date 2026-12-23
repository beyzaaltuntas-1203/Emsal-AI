"""lexagent_agents.py - EmsalAI çok ajanlı katman (v1.4)
Yönlendirici (Router) -> Araştırmacı (Researcher) -> Denetçi (Auditor) -> Yazım (Drafter).
Kural tabanlıdır; LLM yalnızca isteğe bağlıdır ve çıktısı kaynak doğrulamasından geçer.
v1.2: mevzuat katmanı (isteğe bağlı `mev` = lexagent_mevzuat.MevzuatArsivi) ile madde doğrulama.
Bağımlılık: lexagent_core, lexagent_mevzuat, numpy, pandas."""
import re, math
from collections import Counter
import numpy as np
import pandas as pd
import lexagent_core as lx
import lexagent_mevzuat as mz

AGENTS_SURUM = "1.4"

UYARI_METNI = ("Bu çıktı hukuki karar destek ve ön değerlendirme amaçlıdır; hukuki danışmanlık değildir ve kesin sonuç içermez. "
               "Her çıkarım ilgili karar/kaynak metinleriyle bir avukat tarafından doğrulanmalıdır.")

SONUC_ADI = {"ONAMA": "onama", "DUZELTEREK_ONAMA": "düzeltilerek onama", "BOZMA": "bozma", "RED": "red (usulî)",
             "KALDIRMA": "kaldırma", "GERI_CEVIRME": "geri çevirme", "IADE": "iade", "GONDERME": "başka daireye gönderme",
             "TEVDI": "tevdi", "KARAR_YER_YOK": "karar verilmesine yer olmadığı", "BULUNAMADI": "belirlenemedi"}

# ============================ Kişisel veri (kısmi maskeleme) ============================
_KURUM = re.compile(r"\bA\.?Ş\b|(?i:\bLtd|Kurum|Bakanlı|Başkanlı|Belediye|Sigorta|Banka|Hazine|Şirket|Müdürlü|Vakıf|Dernek|Sendika|Üniversite|Genel)")
_SIRKET_EKI = re.compile(r"^\s*(?:A\.?\s?Ş|Ltd|Şti|Şirketi|Bankası|Sigorta|San\.|Tic\.)")
_ISIM = re.compile(r"\b((?i:mirasçı|davacı|davalı|sanık|müşteki|katılan|mağdur|Av\.|müdafii|vekili|hükümlü|borçlu|alacaklı|kiracı|kiraya veren|işçi|işveren"
                   r"|başvurucular|başvurucu|raportör|şüpheli))"
                   r"(\s+(?:(?:Av\.|Avukat)\s*)?)([A-ZÇĞİÖŞÜ][a-zçğıöşü’']+(?:\s+(?:[A-ZÇĞİÖŞÜ][a-zçğıöşü’']+|[A-ZÇĞİÖŞÜ]{2,}(?![a-zçğıöşü]))){0,2})")

def kisisel_veri_maskele(metin):
    """KISMİ maskeleme: unvan/rol sözcüğünden sonra gelen büyük harfle başlayan adları [İSİM] yapar.
    Garanti vermez (kayıpları olabilir); amaç, gösterilen alıntılarda riski azaltmaktır."""
    def deg(m):
        ad = m.group(3)
        sonraki = m.string[m.end(): m.end() + 14]
        if _KURUM.search(ad) or _SIRKET_EKI.match(sonraki):
            return m.group(0)
        return f"{m.group(1)}{m.group(2)}[İSİM]"
    t = _ISIM.sub(deg, metin)
    t = re.sub(r"\b\d{11}\b", "[TCKN]", t)
    t = re.sub(r"\bTR\d{2}(?:\s?\d{4}){5}\s?\d{2}\b", "[IBAN]", t)
    return t

# ============================ Yönlendirici ============================
def yonlendir(metin):
    """Kullanıcı girdisini 'arama' | 'sozlesme' | 'taslak' | 'mevzuat' olarak sınıflar (kural tabanlı).
    'mevzuat': yalnızca 'TBK 344' gibi tek madde sorgusu ya da 'madde'/'kanun' içeren kısa soru."""
    t = lx.tr_lower(metin.strip())
    if _dogrudan_madde(metin):
        return "mevzuat"
    if len(t) < 200 and re.search(r"\b(?:hangi|ne\s+diyor|metni|maddesi|madde)\b", t) and re.search(r"\b(?:kanun|madde|maddesi|anayasa)\w*", t) \
            and not re.search(r"(?:hazırla|yaz|oluştur)", t):
        return "mevzuat"
    bas = t[:250]
    if re.search(r"\b(?:dilekçe|ihtarname|ihtar|taslak|mütalaa)\w*", bas) and re.search(r"(?:hazırla|yaz|oluştur|taslağ)", bas):
        return "taslak"
    maddeler = len(re.findall(r"(?m)^\s*(?:madde\s*)?\d{1,2}\s*[-.)]\s+\S", t))
    if len(t) > 600 and (maddeler >= 3 or "işbu sözleşme" in t or t.count("taraf") >= 6):
        return "sozlesme"
    return "arama"

# ============================ Araştırmacı ============================
def kunye(df, i):
    r = df.iloc[i]
    tarih = str(r.get("karar_tarihi", "") or "")[:10]
    return f"Yargıtay {r['court']}, E. {r['esas_no']}, K. {r['karar_no']}" + (f", T. {tarih}" if tarih else "")

def belge_tokenlari(df):
    t = []
    for r in df.itertuples():
        metin = f"{lx_s(r.court)}. {lx_s(getattr(r, 'suc', ''))} {lx_s(getattr(r, 'alt_hukum', ''))}. {lx_s(r.ret_metni)}"
        atiflar = [a for a in lx_s(getattr(r, "atif", "")).split(" | ") if a]
        t.append(lx.tokenize(metin) + lx.atif_tokenlari(atiflar))
    return t

def lx_s(x):
    return "" if x is None or (isinstance(x, float) and x != x) else str(x)

_KUNYE_BAS = re.compile(r"^.{0,80}?\d{4}/\d+\s*E\.\s*,?\s*\d{4}/\d+\s*K\.\s*|\"?İçtihat Metni\"?|^\s*MAHKEMESİ\s*:[^\n]{0,80}?(?=\s[A-ZÇĞİÖŞÜ][a-zçğıöşü])", re.M)

def alinti_temizle(t):
    """Alıntının başındaki künye/başlık tekrarını atar (künye zaten ayrı sütunda)."""
    t = re.sub(r"\s+", " ", _KUNYE_BAS.sub(" ", lx_s(t))).strip()
    return re.sub(r"^(?:MAHKEMESİ|Mahkemesi)\s*:\s*", "", t)

def taslak_turu_bul(metin):
    t = lx.tr_lower(metin)
    if "ihtar" in t: return "ihtarname"
    if "cevap" in t: return "cevap dilekçesi"
    if "mütalaa" in t: return "hukuki mütalaa"
    return "dava dilekçesi"

class Arastirmaci:
    def __init__(self, df, arama, min_n=20):
        self.df, self.arama, self.min_n = df.reset_index(drop=True), arama, min_n

    def ara(self, sorgu, k=15, daireler=None, yil_min=None, k_dagilim=30):
        """Döner: dict(idx, rapor, atiflar, tablo). Dağılım, k_dagilim en benzer karardan hesaplanır."""
        sonuc = self.arama.ara(sorgu, k=max(k, k_dagilim) * (4 if (daireler or yil_min) else 1), havuz=400)
        idx = [i for i, _ in sonuc]
        if daireler:
            idx = [i for i in idx if self.df["court"].iat[i] in daireler]
        if yil_min:
            idx = [i for i in idx if int(self.df["year"].iat[i]) >= int(yil_min)]
        dagilim_idx = idx[:k_dagilim]
        rapor = lx.olasilik_raporu([(self.df["sonuc"].iat[i], bool(self.df["karma"].iat[i])) for i in dagilim_idx], min_n=self.min_n)
        goster = idx[:k]
        atif = Counter()
        for i in dagilim_idx:
            for a in lx_s(self.df["atif"].iat[i]).split(" | "):
                if a: atif[a] += 1
        satirlar = []
        for sira, i in enumerate(goster, start=1):
            r = self.df.iloc[i]
            satirlar.append({"Sıra": sira, "Künye": kunye(self.df, i), "Sonuç": SONUC_ADI.get(r["sonuc"], r["sonuc"]),
                             "Alıntı": kisisel_veri_maskele(alinti_temizle(r["ret_metni"])[:260]) + " ..."})
        return {"idx": goster, "rapor": rapor, "atiflar": atif.most_common(8), "tablo": pd.DataFrame(satirlar)}

def dagilim_metni(rapor, dogrulama_notu=""):
    """Olasılık yerine 'benzer kararların sonuç dağılımı' dili; yetersiz emsalde sayı göstermez."""
    if not rapor["yeterli"]:
        return f"**Yeterli emsal bulunamadı** (esasa ilişkin {rapor['esas_n']} karar; asgari {rapor.get('min_n', 20)}). Bu nedenle sonuç dağılımı gösterilmiyor."
    o, b = rapor["onama"], rapor["bozma"]
    s = (f"**Benzer {rapor['esas_n']} esasa ilişkin kararın dağılımı:** {o['adet']} onama (%{o['oran']*100:.0f}; %95 aralık "
         f"%{o['aralik'][0]*100:.0f}–%{o['aralik'][1]*100:.0f}), {b['adet']} bozma. "
         f"Ayrıca {rapor['usul_diger']} usulî/diğer ve {rapor['karma']} karma karar hesaba katılmadı.\n\n"
         "_Bu, davanızın sonucuna dair bir tahmin değil, benzer kararlarda görülen sonuçların dağılımıdır._")
    if dogrulama_notu:
        s += f"\n\n⚠ {dogrulama_notu}"
    return s

# ============================ Denetçi: sözleşme ön tarama ============================
_BASLIK = re.compile(r"(?m)^[ \t]*(?:madde[ \t]*)?(\d{1,2})[ \t]*[-.)–][ \t]*(.{0,120})$", re.I)

def maddelere_bol(metin):
    m = list(_BASLIK.finditer(metin))
    if len(m) >= 3:
        out = []
        for j, x in enumerate(m):
            son = m[j + 1].start() if j + 1 < len(m) else len(metin)
            out.append((x.group(1), x.group(2).strip(), metin[x.start():son].strip()))
        return out
    paragraflar = [p.strip() for p in re.split(r"\n\s*\n", metin) if len(p.strip()) > 40]
    return [(str(i + 1), p[:60], p) for i, p in enumerate(paragraflar)]

_PARA = re.compile(r"(\d[\d.,]*)\s*(?:tl|₺|türk\s+lirası|usd|eur|avro|dolar)")
_ORAN = re.compile(r"(?:%|yüzde)\s*(\d+(?:[.,]\d+)?)")

def _oranlar(t):
    return [f"%{o}" for o in _ORAN.findall(t)]

def _tutarlar(t):
    return [m.strip() for m in _PARA.findall(t)][:3]

# (tür, desen, taban seviye, açıklama)
_KURALLAR_SOZ = [
    ("cezai_sart", r"cezai\s+şart|ceza\s+koşulu|götürü\s+tazminat", "orta", "Cezai şart/götürü tazminat hükmü"),
    ("tek_tarafli_fesih", r"tek\s+taraflı\s+(?:olarak\s+)?fesih|herhangi\s+bir\s+(?:gerekçe|sebep|neden)\s+göstermeksizin|bildirimsiz\s+fesih|ihbar\s+süresi\s+(?:olmaksızın|vermeksizin)|derhal\s+fesih",
     "yüksek", "Gerekçesiz/bildirimsiz ya da tek taraflı fesih ifadesi"),
    ("yetki", r"yetkili\s+(?:mahkeme|icra)|münhasıran\s+yetkili|tahkim|(?:mahkemeleri|icra\s+daireleri)[^.]{0,40}yetkili", "düşük", "Yetki / uyuşmazlık çözümü hükmü"),
    ("gizlilik", r"gizlilik|ticari\s+sır|gizli\s+bilgi", "düşük", "Gizlilik hükmü"),
    ("otomatik_yenileme", r"otomatik\s+(?:olarak\s+)?(?:yenilen|uzat|uzar)|kendiliğinden\s+(?:yenilen|uzar|uzat)|süresiz", "orta", "Otomatik yenileme / süresizlik"),
    ("sorumluluk_sinirlama", r"sorumlu\s+tutulamaz|sorumluluk\s+kabul\s+etmez|hiçbir\s+sorumluluk|sorumluluğu\s+.{0,40}sınırlı", "yüksek", "Sorumluluğu sınırlayan/ortadan kaldıran ifade"),
    ("temerrut_faiz", r"temerrüt\s+faiz|gecikme\s+faiz|faiz", "orta", "Faiz / temerrüt hükmü"),
    ("rekabet_yasagi", r"rekabet\s+yasağı|münhasırlık|inhisar", "orta", "Rekabet yasağı / münhasırlık"),
]
_PUAN = {"düşük": 1, "orta": 2, "yüksek": 3}

# Müzakere notu: kesin öneri değil, avukatın değerlendirmesi için kontrol sorusu
_MUZAKERE = {
    "cezai_sart": "Cezai şartın miktarı/oranı ve üst sınırı karşılıklı ve orantılı mı? Toplam tutara tavan konulması değerlendirilebilir.",
    "tek_tarafli_fesih": "Fesih hakkı her iki tarafa eşit tanınıyor mu? Makul bir bildirim süresi ve haklı neden şartı eklenmesi değerlendirilebilir.",
    "yetki": "Seçilen yer mahkemesi / tahkim, taraflar ve uyuşmazlık türü bakımından uygun ve geçerli mi kontrol edilmeli.",
    "gizlilik": "Gizlilik yükümlülüğünün süresi, kapsamı ve istisnaları (kanuni zorunluluk vb.) tanımlı mı?",
    "otomatik_yenileme": "Yenilemeden çıkış için bildirim süresi ve yöntemi açıkça yazılı mı?",
    "sorumluluk_sinirlama": "Sorumluluk sınırlaması kast ve ağır ihmal hallerini de kapsıyorsa geçerliliği avukatça incelenmeli; karşılıklılık değerlendirilmeli.",
    "temerrut_faiz": "Faiz oranı ve başlangıç tarihi açık mı? Oranın uygulanabilirliği avukatça kontrol edilmeli.",
    "rekabet_yasagi": "Rekabet yasağının süre, yer ve konu bakımından sınırları belirli mi?",
}

# Sözleşme işareti -> ilgili OLABİLECEK kanun maddeleri. (kanun_no, madde, beklenen içerik düzenli ifadeleri, not)
# Madde metni her zaman mevzuat tablosundan gelir; 'beklenen' ifadeler metinde yoksa eşleştirme GÖSTERİLMEZ
# (numara yanlış/kaymışsa uydurma bağlantı kurulmasın diye). Bu bir uygunluk değerlendirmesi değildir.
ILGILI_MADDELER = {
    "cezai_sart": [(6098, "179", [r"ceza"], "ceza koşulu ile asıl borç ilişkisi"),
                   (6098, "182", [r"ceza\s+koşul", r"indir"], "aşırı ceza koşulunun hâkimce indirilmesi"),
                   (6102, "22", [r"(?:ceza\s+koşul|sözleşme\s+ceza)", r"indir"], "borçlu tacirse fahişlik gerekçesiyle indirim istenememesi")],
    "tek_tarafli_fesih": [(6098, "25", [r"genel\s+işlem\s+koşul"], "metin genel işlem koşulu niteliğindeyse içerik denetimi")],
    "sorumluluk_sinirlama": [(6098, "115", [r"ağır\s+kusur"], "sorumluluktan kurtulma anlaşmalarının sınırı"),
                             (6098, "25", [r"genel\s+işlem\s+koşul"], "metin genel işlem koşulu niteliğindeyse içerik denetimi")],
    "temerrut_faiz": [(6098, "117", [r"temerrü"], "borçlunun temerrüdü"),
                      (6098, "120", [r"temerrüt\s+faizi"], "temerrüt faizi oranı")],
    "rekabet_yasagi": [(6098, "444", [r"rekabet"], "iş sözleşmesinde rekabet yasağının koşulları"),
                       (6098, "445", [r"rekabet"], "rekabet yasağının sınırları")],
    "yetki": [(6100, "17", [r"yetkili", r"tacir"], "yetki sözleşmesi (tacirler / kamu tüzel kişileri)")],
}
_TAHKIM = (6100, "412", [r"tahkim"], "tahkim sözleşmesi")

def ilgili_maddeler(mev, tur, govde=""):
    """Döner: (dogrulanan=[{kisa, baslik, metin, not}], elenen=[(kısa künye, neden)])."""
    aday = list(ILGILI_MADDELER.get(tur, []))
    if tur == "yetki" and re.search(r"tahkim", lx.tr_lower(govde)):
        aday.append(_TAHKIM)
    ok, elenen = [], []
    for no, madde, beklenen, notu in aday:
        g = mev.dogrula(no, madde, beklenen=beklenen)
        if g["bulundu"]:
            ok.append({"kisa": g["kisa"], "baslik": g["baslik"], "metin": g["metin"], "not": notu})
        else:
            elenen.append((mz.kisa_kunye(no, madde), g["neden"]))
    return ok, elenen

def sozlesme_tara(metin):
    """Madde bazında dikkat işaretleri. HUKUKİ RİSK DEĞERLENDİRMESİ DEĞİLDİR: yalnızca metinde bulunan ifadeleri gösterir.
    Döner: dict(maddeler=[...], genel=[...], puan_toplam)"""
    maddeler, bulunan_turler = [], set()
    for no, baslik, govde in maddelere_bol(metin):
        t = lx.tr_lower(govde)
        bulgular, seviye = [], None
        for tur, desen, taban, aciklama in _KURALLAR_SOZ:
            if re.search(desen, t):
                bulunan_turler.add(tur)
                sev = taban
                ek = []
                if tur == "cezai_sart":
                    ek = _oranlar(t) + _tutarlar(t)
                    if re.search(r"günlük|her\s+gün|gün\s+başına|gecikilen\s+her", t): ek.append("gecikme başına (günlük) uygulanıyor")
                if tur == "temerrut_faiz":
                    ek = _oranlar(t)
                if tur == "tek_tarafli_fesih" and re.search(r"her\s+iki\s+taraf|taraflardan\s+her\s+biri|karşılıklı", t):
                    sev, ek = "orta", ["karşılıklı olduğuna dair ifade de var"]
                if tur == "yetki":
                    ek = [f"{x} mahkemeleri" for x in re.findall(r"([A-ZÇĞİÖŞÜa-zçğıöşü]+(?:\s+(?:Merkez|Anadolu|Bölge|\d+\.))?)\s+Mahkemeleri", govde, re.I)
                          if lx.tr_lower(x) not in ("ve", "ile", "tüm", "veya")][:2]
                bulgular.append({"tür": tur, "açıklama": aciklama + (f" ({', '.join(ek)})" if ek else ""), "seviye": sev,
                                 "müzakere": _MUZAKERE.get(tur, "")})
        if bulgular:
            seviye = max((b["seviye"] for b in bulgular), key=lambda s: _PUAN[s])
            maddeler.append({"madde": no, "başlık": baslik, "seviye": seviye, "puan": min(10, sum(_PUAN[b["seviye"]] for b in bulgular) * 1 + (1 if seviye == "yüksek" else 0)),
                             "bulgular": bulgular, "alıntı": re.sub(r"\s+", " ", govde)[:300]})
    genel = []
    if "yetki" not in bulunan_turler:
        genel.append("Yetkili mahkeme / tahkim hükmü bulunamadı.")
    if "gizlilik" not in bulunan_turler:
        genel.append("Gizlilik hükmü bulunamadı.")
    if "cezai_sart" not in bulunan_turler:
        genel.append("Cezai şart hükmü bulunamadı (bulunmaması bir sorun olmayabilir).")
    toplam = min(10, sum(m["puan"] for m in maddeler) // max(1, len(maddeler) // 2 or 1)) if maddeler else 0
    return {"maddeler": maddeler, "genel": genel, "madde_sayisi": len(maddelere_bol(metin)), "puan_toplam": toplam}

def sozlesme_metni(rapor, mevzuat_bagli=False):
    if not rapor["maddeler"]:
        return "Dikkat işareti taşıyan madde bulunamadı. " + " ".join(rapor["genel"])
    s = [f"**{rapor['madde_sayisi']} maddede {len(rapor['maddeler'])} madde dikkat işareti taşıyor.** "
         "_Ön tarama; hukuki değerlendirme değildir._\n\n<details><summary>Yöntem notu</summary>\n\n"
         "Yalnızca metindeki ifadeler işaretlenir; bir hukuki risk değerlendirmesi ya da kanuna aykırılık tespiti değildir. "
         + ("İlgili olabilecek kanun maddeleri kural tabanlı eşleştirilmiştir; metinleri mevzuat tablosundan alınmıştır, "
            "uygulanıp uygulanmayacağı avukatça değerlendirilmelidir." if mevzuat_bagli else
            "Kanuni dayanak eşleştirmesi için mevzuat tablosu yüklenmedi.") + "\n\n</details>\n"]
    for m in sorted(rapor["maddeler"], key=lambda x: -x["puan"]):
        s.append(f"- **Madde {m['madde']}** ({m['başlık'][:50]}) — dikkat: **{m['seviye']}**, işaret puanı {m['puan']}/10")
        for b in m["bulgular"]:
            s.append(f"    - {b['açıklama']} [{b['seviye']}]")
            if b.get("müzakere"):
                s.append(f"        - _Müzakere notu (avukat değerlendirmesi için):_ {b['müzakere']}")
            for h in b.get("maddeler", []):
                s.append(f"        - 📖 _İlgili olabilecek hüküm:_ **{h['kisa']}**" + (f" ({h['baslik']})" if h["baslik"] else "")
                         + f" — {h['not']}: “{_kisalt(h['metin'], 260)}”")
        s.append(f"    - _Alıntı:_ “{kisisel_veri_maskele(m['alıntı'])}”")
    if rapor["genel"]:
        s.append("\n**Genel:** " + " ".join(rapor["genel"]))
    return "\n".join(s)

# ============================ Denetçi: atıf doğrulama ============================
_EK = re.compile(r"(?<![\d/])(\d{4})/(\d{1,6})(?![\d/])")
_MADDE = re.compile(r"\b(TCK|CMK|HMK|TBK|TTK|TMK|İİK|CMUK|HUMK|İYUK|FSEK|BK|MK)(?:['’]\w{1,4})?\s+(?:m\.?\s*)?(\d{1,4})\b")

def atif_dogrula(metin, izinli_esas_karar, izinli_atiflar=(), mev=None):
    """Metindeki esas/karar numaralarını ve kanun maddelerini denetler.
    mev yoksa: maddeler, geri getirilen kararlardaki atıflarla karşılaştırılır (v1.1 davranışı).
    mev varsa: maddeler mevzuat tablosunda aranır; tabloda olmayan, mülga ya da tanınmayan her atıf işaretlenir.
    Döner: dict(uyarilar=[...], dogrulanan, dogrulanamayan, madde_dogrulanamayan, madde_dogrulanan)"""
    if mev is not None:
        return _atif_dogrula_mev(metin, izinli_esas_karar, mev)
    izinli = set(izinli_esas_karar)
    izinli_m = {a.upper().replace(" ", "") for a in izinli_atiflar}
    uyar, ok, yok = [], [], []
    for y, n in sorted(set(_EK.findall(metin))):
        k = f"{y}/{n}"
        (ok if k in izinli else yok).append(k)
    mad_yok = []
    for a, n in sorted(set(_MADDE.findall(metin))):
        if f"{a}{n}".upper() not in izinli_m:
            mad_yok.append(f"{a} {n}")
    if yok:
        uyar.append("Doğrulanamayan esas/karar numarası: " + ", ".join(yok))
    if mad_yok:
        uyar.append("Veri tabanında doğrulanmamış kanun maddesi atfı (avukat denetimi gerekli): " + ", ".join(mad_yok))
    return {"uyarilar": uyar, "dogrulanan": ok, "dogrulanamayan": yok, "madde_dogrulanamayan": mad_yok, "madde_dogrulanan": []}

def _esas_karar_denetle(metin, izinli_esas_karar):
    izinli = set(izinli_esas_karar)
    ok, yok = [], []
    for y, n in sorted(set(_EK.findall(metin))):
        k = f"{y}/{n}"
        (ok if k in izinli else yok).append(k)
    return ok, yok

def _atif_dogrula_mev(metin, izinli_esas_karar, mev):
    ok, yok = _esas_karar_denetle(metin, izinli_esas_karar)
    m_ok, m_yok = [], []
    for g, no, n in mz.metinden_atiflar(metin):
        r = mev.getir(no, n)
        if r["bulundu"] and not r.get("islenmis"):
            m_ok.append(g)
        else:
            m_yok.append(f"{g} ({r.get('neden', 'madde metni yok')})")
    uyar = []
    if yok:
        uyar.append("Doğrulanamayan esas/karar numarası: " + ", ".join(yok))
    if m_yok:
        uyar.append("Mevzuat tablosunda doğrulanamayan kanun maddesi atfı (avukat denetimi gerekli): " + ", ".join(m_yok))
    return {"uyarilar": uyar, "dogrulanan": ok, "dogrulanamayan": yok, "madde_dogrulanamayan": m_yok, "madde_dogrulanan": m_ok}

def _kisalt(t, n):
    t = re.sub(r"\s+", " ", lx_s(t)).strip()
    if len(t) <= n:
        return t
    k = t[:n].rsplit(" ", 1)[0]
    return k + " …"

# ============================ Mevzuat ajanı ============================
def madde_dogrula_listesi(mev, atiflar, sayim=None):
    """atiflar: ['TBK 344', ...] ya da [(gösterim, kanun_no, madde_no)]. Döner: [{atif, durum, kisa, baslik, metin, neden, n}]"""
    out = []
    for a in atiflar:
        if isinstance(a, tuple):
            g, no, n = a
        else:
            p = mz.atif_ayristir(a)
            if not p:
                out.append({"atif": a, "durum": "tanınmadı", "neden": "kısaltma tanınmıyor", "n": (sayim or {}).get(a)}); continue
            g, (no, n) = a, p
        r = mev.getir(no, n)
        ok = r["bulundu"] and not r.get("islenmis")
        out.append({"atif": g, "durum": "doğrulandı" if ok else "doğrulanamadı", "kisa": r.get("kisa", g),
                    "baslik": r.get("baslik", ""), "metin": r.get("metin", "") if ok else "",
                    "neden": "" if ok else r.get("neden", "madde metni yok"), "coklu": r.get("coklu", False),
                    "n": (sayim or {}).get(g)})
    return out

def _kanun_adi(ad):
    """Gösterim için: kaynaktaki dipnot işaretlerini atar ('TÜRK TİCARET KANUNU [1]' -> 'TÜRK TİCARET KANUNU')."""
    return re.sub(r"\s*\[\d{1,3}\]", "", lx_s(ad)).strip()

def madde_md(r, n=1200):
    """Tek madde (getir sonucu) için Markdown."""
    if not r["bulundu"]:
        return f"**Madde getirilemedi:** {r['neden']}."
    s = (f"### {r['kisa']}" + (f" — {r['baslik']}" if r["baslik"] else "") +
         f"\n_{r['kanun_no']} sayılı {_kanun_adi(r['kanun_adi'])[:120]}_" + (f" · Bölüm: {r['bolum']}" if r.get("bolum") else "")
         + f"\n\n> {_kisalt(r['metin'], n)}")
    if r.get("coklu"):
        s += "\n\n⚠ Bu numarada birden fazla kayıt bulundu; asıl kanun metnindeki ilk kayıt gösteriliyor."
    if r.get("url"):
        s += f"\n\nKaynak: {r['url']}"
    return s + "\n\n" + MEVZUAT_NOTU

MEVZUAT_NOTU = ("_Madde metni `hasankursun/turkish-legislation-corpus` (CC-BY-4.0, mevzuat.gov.tr kaynaklı) setinden alınmıştır. "
                "Resmî metin değildir; güncel hâli mevzuat.gov.tr'den kontrol edilmelidir._")

_DOGRUDAN = re.compile(r"^\s*(\S+?)(?:['’]\w{1,4})?\s+(?:m\.|md\.|madde)?\s*(\d{1,4}(?:/[A-ZÇĞİÖŞÜ])?)\s*$", re.I)
_DOGRUDAN_TUR = re.compile(r"^\s*(\S+?)\s+(ek|geçici)\s+(?:m\.|md\.|madde)?\s*(\d{1,4}(?:/[A-ZÇĞİÖŞÜ])?)\s*$", re.I)

def _dogrudan_madde(q):
    """'TBK 344' / 'TBK geçici 1' / '6098 m. 344' -> (kanun, tur, madde); tanınan kısaltma ya da kanun no değilse None."""
    q = lx_s(q).strip()
    m2 = _DOGRUDAN_TUR.match(q)
    m1 = None if m2 else _DOGRUDAN.match(q)
    if not (m1 or m2):
        return None
    kanun, tur, madde = (m2.group(1), {"ek": "ek", "geçici": "gecici"}[lx.tr_lower(m2.group(2))], m2.group(3)) if m2 \
        else (m1.group(1), "madde", m1.group(2))
    kanun = re.sub(r"['’]\w{0,4}$", "", kanun)
    if not ((kanun.isdigit() and len(kanun) >= 3) or lx.tr_upper(kanun) in mz.KISALTMA):
        return None
    return kanun, tur, lx.tr_upper(madde)

def karar_atiflari(df, i):
    """Bir karardaki madde atıfları: kısaltmalı atıflar (atif sütunu) + metinde görünen 'N sayılı Kanun'un M. maddesi' kalıbı.
    İşlenmiş veride tam metin tutulmadığından yalnızca ret_metni + son_metin taranır (tam liste olmayabilir)."""
    r = df.iloc[i]
    metin = " ".join([lx_s(r.get("atif", "")).replace(" | ", " ; "), lx_s(r.get("ret_metni", "")), lx_s(r.get("son_metin", ""))])
    return mz.metinden_atiflar(metin)

def madde_listesi_md(liste, metin_n=500):
    """madde_dogrula_listesi çıktısı -> açılır (details) Markdown satırları."""
    s = []
    for x in liste:
        say = f" — {x['n']} kararda" if x.get("n") else ""
        if x["durum"] == "doğrulandı":
            s.append(f"<details><summary>✓ <b>{x['kisa']}</b>" + (f" ({x['baslik']})" if x.get("baslik") else "") + f"{say}</summary>\n\n"
                     f"> {_kisalt(x['metin'], metin_n)}\n\n</details>")
        else:
            s.append(f"- ⚠ **{x['atif']}**{say}: {x['neden']} — metin gösterilmiyor")
    return "\n".join(s)

def karar_madde_md(mev, df, i):
    at = karar_atiflari(df, i)
    if not at:
        return "_Bu kararın işlenmiş metninde kanun maddesi atfı bulunamadı._"
    return ("**Atıf yapılan maddeler** (metinler mevzuat tablosundan; karar tarihindeki hâli farklı olabilir):\n\n"
            + madde_listesi_md(madde_dogrula_listesi(mev, at)))

def mevzuat_ajani(mev, sorgu, k=10, kanunlar=None):
    """'TBK 344' / '6098 344' / 'TBK geçici 1' -> doğrudan madde getirir; aksi hâlde maddeler içinde BM25 araması yapar."""
    iz = ["Yönlendirici → Araştırmacı ajan (mevzuat)"]
    q = lx_s(sorgu).strip()
    dm = _dogrudan_madde(q)
    if dm:
        kanun, tur, madde = dm
        r = mev.getir(kanun, madde, tur)
        iz.append("Araştırmacı: doğrudan madde getirme → " + ("bulundu" if r["bulundu"] else r["neden"]))
        tab = pd.DataFrame([{"Sıra": 1, "Madde": r.get("kisa", q), "Başlık": r.get("baslik", ""),
                             "Alıntı": _kisalt(r.get("metin", ""), 200) if r["bulundu"] else r["neden"]}])
        return {"rota": "mevzuat", "iz": iz, "md": madde_md(r), "tablo": tab, "idx": []}
    sonuc = mev.ara(q, k=k, kanunlar=kanunlar)
    iz.append(f"Araştırmacı: madde metinlerinde {'anlamsal' if getattr(mev, 'emb', None) is not None else 'BM25'} arama → {len(sonuc)} madde")
    if not sonuc:
        return {"rota": "mevzuat", "iz": iz, "md": "**Eşleşen madde bulunamadı.** Farklı sözcükler deneyin ya da 'TBK 344' biçiminde yazın.",
                "tablo": pd.DataFrame(), "idx": []}
    satir = []
    for j, (i, sk) in enumerate(sonuc, start=1):
        r = mev.df.iloc[i]
        satir.append({"Sıra": j, "Madde": mz.kisa_kunye(r["kanun_no"], r["madde_no"], r["tur"]),
                      "Kanun": _kisalt(_kanun_adi(r["kanun_adi"]), 60), "Başlık": r["baslik"] or _kisalt(r.get("bolum", ""), 60),
                      "Alıntı": _kisalt(r["metin"], 200)})
    yontem = "anlam benzerliğine göre sıralı" if getattr(mev, "emb", None) is not None else "anahtar sözcük eşleşmesine göre sıralı"
    md = f"**{len(sonuc)} madde bulundu** ({yontem}; ilgililik avukatça değerlendirilmeli)."
    return {"rota": "mevzuat", "iz": iz, "md": md, "tablo": pd.DataFrame(satir), "idx": [i for i, _ in sonuc]}

# ============================ Yazım ajanı ============================
def taslak_olustur(tur, mahkeme, davaci, davali, konu, olay, talepler, emsal_kunyeleri, atif_sayim, dogrulanmis_maddeler=None):
    """Deterministik taslak iskeleti. Hukuki nedenler ve kanun maddeleri avukata bırakılır;
    emsal kararlar ve atıf sayıları YALNIZCA geri getirilen gerçek kararlardan gelir."""
    bas = {"dava dilekçesi": "DAVA DİLEKÇESİ", "cevap dilekçesi": "CEVAP DİLEKÇESİ", "ihtarname": "İHTARNAME", "hukuki mütalaa": "HUKUKİ MÜTALAA"}.get(tur, tur.upper())
    s = []
    s.append("[TASLAK - AVUKAT DENETİMİNDEN GEÇMEDEN KULLANILMAMALIDIR]\n")
    if tur == "ihtarname":
        s.append(f"KEŞİDECİ: {davaci or '[...]'}\nMUHATAP: {davali or '[...]'}\nKONU: {konu or '[...]'}\n")
    else:
        s.append(f"{(mahkeme or '[...] MAHKEMESİ').upper()}'NE\n")
        s.append(f"{'DAVACI' if tur != 'cevap dilekçesi' else 'DAVALI'}: {davaci or '[...]'}\n{'DAVALI' if tur != 'cevap dilekçesi' else 'DAVACI'}: {davali or '[...]'}\nKONU: {konu or '[...]'}\n")
    s.append("AÇIKLAMALAR:")
    s.append(olay.strip() if olay and olay.strip() else "[Olay anlatımı buraya]")
    s.append("\nHUKUKİ NEDENLER:")
    s.append("[Uygulanacak kanun hükümleri avukat tarafından eklenmelidir.]")
    if dogrulanmis_maddeler is not None:
        # v1.2: yalnızca mevzuat tablosunda DOĞRULANMIŞ madde metinleri yazılır
        if dogrulanmis_maddeler:
            s.append("Benzer emsal kararlarda atıf yapılan ve metni mevzuat tablosunda doğrulanan hükümler "
                     "(bilgi amaçlı; uygulanabilirliği avukatça değerlendirilmelidir):")
            for m in dogrulanmis_maddeler:
                s.append(f"- {m['kisa']}" + (f" ({m['baslik']})" if m.get("baslik") else "")
                         + (f" [{m['n']} kararda]" if m.get("n") else "") + f": “{_kisalt(m['metin'], 400)}”")
        else:
            s.append("[Emsal kararlarda mevzuat tablosunda doğrulanabilen bir madde atfı bulunamadı.]")
    elif atif_sayim:
        s.append("Aşağıdaki hükümler, benzer emsal kararlarda sıkça atıf yapılan maddelerdir (bilgi amaçlı, hukuki değerlendirme değildir): "
                 + ", ".join(f"{a} ({n} kararda)" for a, n in atif_sayim))
    s.append("\nEMSAL KARARLAR:")
    if emsal_kunyeleri:
        for i, k in enumerate(emsal_kunyeleri, start=1):
            s.append(f"{i}. {k}")
        s.append("[Emsal kararların konuya uygunluğu avukat tarafından doğrulanmalıdır.]")
    else:
        s.append("[Emsal karar bulunamadı]")
    s.append("\nDELİLLER:\n[...]")
    s.append("\nSONUÇ VE İSTEM:")
    s.append(talepler.strip() if talepler and talepler.strip() else "[Talepler buraya]")
    s.append("\n" + UYARI_METNI)
    return "\n".join(s)

def llm_istemi(taslak, emsaller_metin):
    sistem = ("Sen Türk hukuku alanında hukuki taslak metin yazan bir asistansın. KURALLAR: (1) Yalnızca aşağıdaki KAYNAKLAR bölümündeki "
              "karar künyelerine atıf yapabilirsin; her atıfı künyeyi aynen yazarak yap. (2) Kanun maddesi uydurma; verilmemişse "
              "'[madde avukat tarafından eklenecek]' yaz. (3) Olguları değiştirme, yeni olgu ekleme. (4) Kesin hüküm dili kullanma. "
              "(5) Çıktıyı resmî Türk hukuk dilinde, verilen taslağın bölüm yapısını koruyarak yaz.")
    kullanici = f"TASLAK:\n{taslak}\n\nKAYNAKLAR:\n{emsaller_metin}\n\nGörev: Taslağın AÇIKLAMALAR ve SONUÇ VE İSTEM bölümlerini hukuk diliyle düzenle."
    return sistem, kullanici

def llm_gelistir(taslak, emsaller_metin, api_key, model="claude-sonnet-5-5", max_tokens=2500):
    """İSTEĞE BAĞLI. Anthropic API anahtarı gerekir. Hata olursa None döner (çağıran taslağa geri düşer)."""
    try:
        import anthropic
        c = anthropic.Anthropic(api_key=api_key)
        sistem, kullanici = llm_istemi(taslak, emsaller_metin)
        r = c.messages.create(model=model, max_tokens=max_tokens, system=sistem, messages=[{"role": "user", "content": kullanici}])
        return "".join(b.text for b in r.content if getattr(b, "type", "") == "text")
    except Exception as e:
        return None


# ============================ Belge okuma ============================
def belge_oku(yol):
    """.txt / .docx / .pdf (metin katmanlı) okur. Taranmış PDF için OCR bu sürümde YOK: boş/az metin döner ve uyarı verilir."""
    y = str(yol).lower()
    try:
        return _belge_oku(yol, y)
    except Exception:
        return ""          # bozuk/şifreli dosya: çağıran "metin okunamadı" der

def _belge_oku(yol, y):
    if y.endswith(".docx"):
        import docx
        d = docx.Document(yol)
        return "\n".join(p.text for p in d.paragraphs)
    if y.endswith(".pdf"):
        from pypdf import PdfReader
        return "\n".join((p.extract_text() or "") for p in PdfReader(yol).pages)
    for kod in ("utf-8", "cp1254", "latin-1"):
        try:
            return open(yol, encoding=kod).read()
        except UnicodeDecodeError:
            continue
    return ""

# ============================ Koordinatör (orkestrasyon) ============================
DOGRULAMA_NOTU = ("Ön ölçüm: bu indekste, kısa olay anlatımından sonuç dağılımı ayırt ediciliği sınırlı bulundu "
                  "(AUC≈0,60; yalnızca daire bilgisi ≈0,52). Dağılım bir eğilim göstergesidir, dava sonucu tahmini olarak kullanılmamalıdır.")

def arama_ajani(arastirmaci, sorgu, k=10, daireler=None, yil_min=None, dogrulama_notu=DOGRULAMA_NOTU, mev=None, ust_madde=8):
    iz = ["Yönlendirici → Araştırmacı ajan (emsal arama)"]
    r = arastirmaci.ara(sorgu, k=k, daireler=daireler or None, yil_min=yil_min)
    iz.append(f"Araştırmacı: hibrit arama (BM25 + anlamsal) → {len(r['idx'])} karar gösteriliyor, dağılım {r['rapor']['toplam_komsu']} karardan")
    iz.append("Denetçi: sonuç dağılımı yalnızca esasa ilişkin, karma olmayan kararlardan; asgari emsal eşiği " + str(arastirmaci.min_n))
    md = [dagilim_metni(r["rapor"], dogrulama_notu)]
    if mev is not None and r["idx"]:
        say = Counter()
        anahtar = {}
        for i in r["idx"]:
            for g, no, n in karar_atiflari(arastirmaci.df, i):
                say[(no, n)] += 1; anahtar[(no, n)] = g
        en = say.most_common(ust_madde)
        if en:
            liste = madde_dogrula_listesi(mev, [(anahtar[x], x[0], x[1]) for x, _ in en], {anahtar[x]: c for x, c in en})
            md.append(f"**Gösterilen {len(r['idx'])} kararda atıf yapılan maddeler** (bilgi amaçlı; metin için başlığa tıklayın):\n\n"
                      + madde_listesi_md(liste, 400))
            iz.append(f"Denetçi: {len(liste)} madde atfı mevzuat tablosunda denetlendi → "
                      f"{sum(x['durum'] == 'doğrulandı' for x in liste)} doğrulandı")
    elif r["atiflar"]:
        md.append("**Benzer kararlarda en sık atıf yapılan hükümler** (bilgi amaçlı): " + ", ".join(f"{a} ({n})" for a, n in r["atiflar"]))
    if len(r["idx"]) == 0:
        md = ["**Eşleşen karar bulunamadı.** Filtreleri gevşetin veya anlatımı ayrıntılandırın."]
    return {"rota": "arama", "iz": iz, "md": "\n\n".join(md), "tablo": r["tablo"], "ham": r}

def sozlesme_ajani(metin, mev=None):
    iz = ["Yönlendirici → Denetçi ajan (sözleşme ön tarama)"]
    r = sozlesme_tara(metin)
    iz.append(f"Denetçi: {r['madde_sayisi']} madde ayrıştırıldı, {len(r['maddeler'])} maddede işaret bulundu (kural tabanlı)")
    if mev is not None:
        n_ok, elenen = 0, set()
        for m in r["maddeler"]:
            for b in m["bulgular"]:
                b["maddeler"], el = ilgili_maddeler(mev, b["tür"], m["alıntı"])
                n_ok += len(b["maddeler"]); elenen.update(f"{k} ({n})" for k, n in el)
        iz.append(f"Araştırmacı (mevzuat): {n_ok} ilgili madde bağlantısı mevzuat tablosundan doğrulandı"
                  + (f"; gösterilmeyen: {', '.join(sorted(elenen))}" if elenen else ""))
    satir = []
    for m in sorted(r["maddeler"], key=lambda x: -x["puan"]):
        x = {"Madde": m["madde"], "Başlık": m["başlık"][:40], "Dikkat": m["seviye"], "Puan (1-10)": m["puan"],
             "İşaretler": "; ".join(b["açıklama"] for b in m["bulgular"])}
        if mev is not None:
            x["İlgili olabilecek hükümler"] = ", ".join(dict.fromkeys(h["kisa"] for b in m["bulgular"] for h in b.get("maddeler", []))) or "—"
        satir.append(x)
    return {"rota": "sozlesme", "iz": iz, "md": sozlesme_metni(r, mevzuat_bagli=mev is not None), "tablo": pd.DataFrame(satir), "ham": r}

def taslak_ajani(arastirmaci, tur, mahkeme, davaci, davali, konu, olay, talepler, k=5, api_key=None, model="claude-sonnet-5-5", mev=None):
    iz = ["Yönlendirici → Araştırmacı (emsal) → Yazım ajanı (taslak) → Denetçi (atıf doğrulama)"]
    sorgu = f"{konu or ''}. {olay or ''}".strip(". ")
    r = arastirmaci.ara(sorgu, k=k) if sorgu else {"idx": [], "atiflar": [], "rapor": None}
    df = arastirmaci.df
    kunyeler = [kunye(df, i) for i in r["idx"]]
    izinli = set()
    for i in r["idx"]:
        izinli.add(str(df["esas_no"].iat[i])); izinli.add(str(df["karar_no"].iat[i]))
    izinli_atif = {a for i in r["idx"] for a in lx_s(df["atif"].iat[i]).split(" | ") if a}
    iz.append(f"Araştırmacı: {len(kunyeler)} emsal künyesi geri getirildi")
    dogrulanmis = None
    if mev is not None:
        sayim = dict(r["atiflar"])
        liste = madde_dogrula_listesi(mev, [a for a, _ in r["atiflar"]], sayim)
        dogrulanmis = [x for x in liste if x["durum"] == "doğrulandı"][:5]
        elenen = [f"{x['atif']} ({x['neden']})" for x in liste if x["durum"] != "doğrulandı"]
        iz.append(f"Denetçi: emsal atıflarından {len(dogrulanmis)} madde mevzuat tablosunda doğrulandı"
                  + (f"; taslağa ALINMAYAN: {', '.join(elenen)}" if elenen else ""))
    taslak = taslak_olustur(tur, mahkeme, davaci, davali, konu, olay, talepler, kunyeler, r["atiflar"][:5], dogrulanmis)
    kaynak = "deterministik iskelet"
    if api_key:
        emsal_metin = "\n".join(f"- {kunye(df, i)}: {kisisel_veri_maskele(lx_s(df['ret_metni'].iat[i])[:600])}" for i in r["idx"])
        if dogrulanmis:
            emsal_metin += "\n\nDOĞRULANMIŞ KANUN MADDELERİ (yalnızca bunlara atıf yapılabilir):\n" + "\n".join(
                f"- {m['kisa']}: {_kisalt(m['metin'], 500)}" for m in dogrulanmis)
        g = llm_gelistir(taslak, emsal_metin, api_key, model=model)
        if g:
            taslak, kaynak = g, f"LLM ({model}) + atıf denetimi"
        else:
            iz.append("Yazım ajanı: LLM çağrısı başarısız, deterministik iskelete geri düşüldü")
    iz.append(f"Yazım ajanı: {kaynak}")
    d = atif_dogrula(taslak, izinli, {a.replace(" ", "") for a in izinli_atif}, mev=mev)
    # kullanıcının kendi yazdığı olgu/talep metnindeki atıflar da denetlenir; uydurma atıf işaretlenir
    iz.append("Denetçi: " + ("tüm esas/karar numaraları geri getirilen kararlarda doğrulandı" if not d["dogrulanamayan"]
                             else f"{len(d['dogrulanamayan'])} doğrulanamayan numara işaretlendi"))
    if mev is not None:
        iz.append(f"Denetçi: taslaktaki madde atıfları mevzuat tablosunda denetlendi → {len(d['madde_dogrulanan'])} doğrulandı, "
                  f"{len(d['madde_dogrulanamayan'])} işaretlendi")
    uyar = "\n".join("⚠ " + u for u in d["uyarilar"])
    return {"rota": "taslak", "iz": iz, "md": uyar, "taslak": taslak, "dogrulama": d, "ham": r}

def iz_metni(iz):
    return "\n".join(f"{j}. {a}" for j, a in enumerate(iz, start=1))

# ============================ Kendi kendini test ============================
def selftest(verbose=True):
    def t(ad, kosul, bilgi=""): assert kosul, f"BAŞARISIZ: {ad} {bilgi}"
    # maskeleme
    m = kisisel_veri_maskele("mirasçı Alparslan Taşcı’ya ve davacı Hayat Varlık Yönetim A.Ş. vekili Av. Ali Veli, TCKN 12345678901")
    t("maske isim", "Alparslan" not in m and "Ali Veli" not in m and "[İSİM]" in m)
    t("maske kurum korunur", "Hayat Varlık Yönetim A.Ş." in m)
    t("maske tckn", "[TCKN]" in m)
    m2 = kisisel_veri_maskele("Başvurucu Murat KARAASLAN 1980 doğumludur. Başvurucu, Ankara İdare Mahkemesinde dava açmıştır.")
    t("maske AYM", "KARAASLAN" not in m2 and "Murat" not in m2 and "Ankara İdare Mahkemesinde" in m2, m2)
    # yönlendirme
    t("route arama", yonlendir("İşçi haksız feshedildi, kıdem tazminatı istiyor") == "arama")
    t("route taslak", yonlendir("Kıdem tazminatı için dava dilekçesi hazırla, davacı işçi") == "taslak")
    soz = "HİZMET SÖZLEŞMESİ\n" + "\n".join(f"Madde {i}- Başlık {i}\nİşbu sözleşme taraflar arasında düzenlenmiştir. " * 3 for i in range(1, 6))
    t("route sözleşme", yonlendir(soz * 2) == "sozlesme")
    # sözleşme tarama
    ornek = ("HİZMET SÖZLEŞMESİ\n\nMadde 1- Konu\nİşbu sözleşme hizmet alımını düzenler.\n\n"
             "Madde 2- Fesih\nİşveren herhangi bir gerekçe göstermeksizin sözleşmeyi tek taraflı olarak feshedebilir. İhbar süresi olmaksızın fesih mümkündür.\n\n"
             "Madde 3- Cezai Şart\nHizmetin gecikmesi halinde gecikilen her gün için sözleşme bedelinin %2'si oranında cezai şart ödenir. Ayrıca 50.000 TL götürü tazminat talep edilir.\n\n"
             "Madde 4- Süre\nSözleşme bir yıl olup otomatik olarak yenilenir.\n\n"
             "Madde 5- Sorumluluk\nHizmet sağlayıcı hiçbir sorumluluk kabul etmez.\n\n"
             "Madde 6- Yetki\nUyuşmazlıklarda İstanbul Mahkemeleri ve İcra Daireleri yetkilidir.\n")
    r = sozlesme_tara(ornek)
    turler = {b["tür"] for m_ in r["maddeler"] for b in m_["bulgular"]}
    t("soz türler", {"tek_tarafli_fesih", "cezai_sart", "otomatik_yenileme", "sorumluluk_sinirlama", "yetki"} <= turler)
    cz = [b for m_ in r["maddeler"] for b in m_["bulgular"] if b["tür"] == "cezai_sart"][0]["açıklama"]
    t("soz cezai oran", "%2" in cz and "günlük" in cz)
    t("soz genel gizlilik yok", any("Gizlilik" in g for g in r["genel"]))
    t("soz yüksek önce", sozlesme_metni(r).index("Madde 2") < sozlesme_metni(r).index("Madde 6"))
    t("soz maddesiz", len(sozlesme_tara("Kısa sözleşme metni, madde yok.")["maddeler"]) == 0)
    # atıf doğrulama
    d = atif_dogrula("Yargıtay 9. HD E. 2017/11057, K. 2018/1234 ve 2099/77 sayılı karar; TCK'nın 53. ve HMK 344 ile BK 999 ve 08/12/2021 tarihli",
                     {"2017/11057", "2018/1234"}, {"TCK 53", "HMK 344"})
    t("atıf doğrulanamayan", d["dogrulanamayan"] == ["2099/77"] and d["madde_dogrulanamayan"] == ["BK 999"])
    t("atıf tarih yanlış pozitif yok", "2021" not in " ".join(d["dogrulanan"] + d["dogrulanamayan"]))
    # taslak
    ts = taslak_olustur("dava dilekçesi", "Ankara 5. İş Mahkemesi", "A", "B", "Alacak", "Olay...", "Talep...", ["Yargıtay 9. HD, E. 2017/1, K. 2018/2"], [("TCK 53", 4)])
    t("taslak bölümleri", all(k in ts for k in ["AÇIKLAMALAR", "HUKUKİ NEDENLER", "EMSAL KARARLAR", "SONUÇ VE İSTEM", "TASLAK"]))
    t("taslak atıf kaynaklı", "TCK 53 (4 kararda)" in ts and "avukat" in ts)
    t("taslak ihtarname", "KEŞİDECİ" in taslak_olustur("ihtarname", "", "A", "B", "K", "", "", [], []))
    # dağılım dili
    rp = lx.olasilik_raporu([("ONAMA", False)] * 15 + [("BOZMA", False)] * 10, min_n=20)
    t("dağılım dili", "tahmin değil" in dagilim_metni(rp) and "kazanma" not in dagilim_metni(rp).lower())
    t("dağılım yetersiz", "Yeterli emsal bulunamadı" in dagilim_metni(lx.olasilik_raporu([("ONAMA", False)] * 3, min_n=20)))
    t("müzakere notu", "Müzakere notu" in sozlesme_metni(r))
    t("alıntı temiz", alinti_temizle('4. Ceza Dairesi 2019/7510 E. , 2021/30010 K. "İçtihat Metni"MAHKEMESİ :Asliye Ceza Mahkemesi SUÇ : Tehdit').startswith("Asliye"))
    t("taslak türü", taslak_turu_bul("Kiracıya İhtarname hazırla") == "ihtarname" and taslak_turu_bul("dilekçe yaz") == "dava dilekçesi")
    t("yetki yeri", "İstanbul mahkemeleri" in sozlesme_metni(r))
    t("belge bozuk", belge_oku("/nonexistent/x.pdf") == "")
    # uçtan uca ajanlar (sahte mini veri)
    sahte = pd.DataFrame({
        "id": [str(i) for i in range(60)], "court": ["9. Hukuk Dairesi"] * 30 + ["12. Ceza Dairesi"] * 30,
        "esas_no": [f"2019/{100+i}" for i in range(60)], "karar_no": [f"2020/{500+i}" for i in range(60)],
        "karar_tarihi": ["2020-01-01"] * 60, "year": [2020] * 30 + [2016] * 30,
        "sonuc": (["ONAMA"] * 20 + ["BOZMA"] * 10) + (["BOZMA"] * 25 + ["IADE"] * 5), "karma": [False] * 60,
        "atif": ["TBK 438 | HMK 344"] * 30 + ["TCK 53"] * 30, "suc": [""] * 30 + ["Tehdit"] * 30, "alt_hukum": [""] * 60,
        "ret_metni": [f"davacı işçi kıdem tazminatı ihbar tazminatı fesih işveren alacak {i}" for i in range(30)]
                     + [f"sanık tehdit suçu mahkumiyet ceza {i}" for i in range(30)]})
    enc = lx.stub_encoder(64)
    tok = belge_tokenlari(sahte)
    ar = Arastirmaci(sahte, lx.Arama(tok, enc(list(sahte["ret_metni"])), enc), min_n=10)
    a = arama_ajani(ar, "işçinin kıdem tazminatı alacağı, işveren feshi", k=5)
    t("ajan arama ilgili", len(a["tablo"]) == 5 and all("9. Hukuk" in x for x in a["tablo"]["Künye"]))
    t("ajan arama dağılım", "tahmin değil" in a["md"] and "AUC" in a["md"])
    t("ajan filtre", all("12. Ceza" in x for x in arama_ajani(ar, "tehdit suçu", k=3, daireler=["12. Ceza Dairesi"])["tablo"]["Künye"]))
    t("ajan yıl filtre", len(arama_ajani(ar, "tehdit suçu", k=3, yil_min=2019)["tablo"]) == 0 or
      all("9. Hukuk" in x for x in arama_ajani(ar, "tehdit suçu", k=3, yil_min=2019)["tablo"]["Künye"]))
    tj = taslak_ajani(ar, "dava dilekçesi", "Ankara 1. İş Mahkemesi", "A", "B", "Kıdem tazminatı",
                      "İşçi kıdem tazminatı alacağı için işveren feshi. Ayrıca 2099/77 sayılı karar.", "Kabulü", k=3)
    t("ajan taslak emsal gerçek", "E. 2019/1" in tj["taslak"] and "2099/77" in tj["dogrulama"]["dogrulanamayan"])
    t("ajan taslak denetim uyarısı", "Doğrulanamayan" in tj["md"])
    sj = sozlesme_ajani(ornek)
    t("ajan sözleşme tablo", len(sj["tablo"]) >= 4 and sj["tablo"]["Puan (1-10)"].iloc[0] == sj["tablo"]["Puan (1-10)"].max())
    # ---- v1.2: mevzuat katmanı (sahte, kısa kanun metinleri; GERÇEK metin değildir)
    def kanun(ad, no, maddeler):
        return f"{ad}\nKanun Numarası : {no}\nKabul Tarihi : 1/1/2011\n" + "".join(f"{b}\nMADDE {n}- {m}\n" for n, b, m in maddeler)
    tbk_ = kanun("TÜRK BORÇLAR KANUNU", 6098, [
        ("25", "İçerik denetimi", "Genel işlem koşullarına, dürüstlük kuralına aykırı olarak karşı taraf aleyhine hükümler konulamaz."),
        ("115", "Sorumluluktan kurtulma anlaşması", "Borçlunun ağır kusurundan sorumlu olmayacağına ilişkin önceden yapılan anlaşma kesin olarak hükümsüzdür."),
        ("117", "Borçlunun temerrüdü", "Muaccel bir borcun borçlusu, alacaklının ihtarıyla temerrüde düşer."),
        ("120", "Sözleşme faizi", "Uygulanacak faiz oranı sözleşmede kararlaştırılmamışsa..."),
        ("179", "Ceza koşulu", "Bir sözleşmenin hiç veya gereği gibi ifa edilmemesi durumu için bir ceza kararlaştırılmışsa..."),
        ("182", "Miktarı", "Taraflar ceza koşulunun miktarını serbestçe belirleyebilirler. Hâkim aşırı gördüğü ceza koşulunu kendiliğinden indirir."),
        ("438", "Kıdem", "Deneme kıdem maddesi.")])
    ttk_ = kanun("TÜRK TİCARET KANUNU", 6102, [("22", "Yanlış içerik", "Bu deneme maddesi beklenen ifadeyi içermez.")])
    hmk_ = kanun("HUKUK MUHAKEMELERİ KANUNU", 6100, [("17", "Yetki sözleşmesi", "Tacirler veya kamu tüzel kişileri, mahkemeyi sözleşmeyle yetkili kılabilirler.")])
    mev = mz.MevzuatArsivi(mz.maddeler_tablosu(pd.DataFrame({"text": [tbk_, ttk_, hmk_], "url": ["u1", "u2", "u3"]})))
    t("route mevzuat", yonlendir("TBK 344") == "mevzuat" and yonlendir("TBK'nın 344") == "mevzuat" and yonlendir("kira 5") == "arama"
      and yonlendir("Ceza koşulu hangi kanun maddesinde düzenlenir?") == "mevzuat")
    mj = mevzuat_ajani(mev, "TBK m. 182")
    t("mevzuat doğrudan", "kendiliğinden indirir" in mj["md"] and "TBK m. 182" in mj["md"] and "CC-BY" in mj["md"])
    t("mevzuat doğrudan yok", "madde veri setinde yok" in mevzuat_ajani(mev, "TBK 9999")["md"])
    t("mevzuat mülga", "mülga" in mevzuat_ajani(mev, "BK 125")["md"])
    ma = mevzuat_ajani(mev, "ceza koşulu indirim", k=3)
    t("mevzuat arama", ma["tablo"]["Madde"].iloc[0] == "TBK m. 182" and len(ma["idx"]) == len(ma["tablo"]))
    t("mevzuat arama boş", "bulunamadı" in mevzuat_ajani(mev, "zzzqqq")["md"])
    ld = madde_dogrula_listesi(mev, ["TBK 438", "HMK 344", "BK 41", "XYZ 3"])
    t("madde listesi", [x["durum"] for x in ld] == ["doğrulandı", "doğrulanamadı", "doğrulanamadı", "tanınmadı"] and "mülga" in ld[2]["neden"])
    tm = taslak_ajani(ar, "dava dilekçesi", "Ankara 1. İş Mahkemesi", "A", "B", "Kıdem tazminatı",
                      "İşçi kıdem tazminatı alacağı için işveren feshi. TCK 999 ve TBK m. 179 uyarınca.", "Kabulü", k=3, mev=mev)
    hn = tm["taslak"].split("HUKUKİ NEDENLER:")[1].split("EMSAL KARARLAR:")[0]
    t("taslak yalnız doğrulanmış", "TBK m. 438" in hn and "Deneme kıdem maddesi" in hn and "HMK 344" not in hn)
    t("taslak denetçi mevzuat", "TCK 999" in " ".join(tm["dogrulama"]["madde_dogrulanamayan"]) and "TBK 179" in tm["dogrulama"]["madde_dogrulanan"]
      and "Mevzuat tablosunda doğrulanamayan" in tm["md"] and any("ALINMAYAN: HMK 344" in x for x in tm["iz"]))
    sm = sozlesme_ajani(ornek, mev=mev)
    cz = [b for m_ in sm["ham"]["maddeler"] for b in m_["bulgular"] if b["tür"] == "cezai_sart"][0]
    t("sözleşme madde eşleşme", [h["kisa"] for h in cz["maddeler"]] == ["TBK m. 179", "TBK m. 182"])
    t("sözleşme yanlış içerik elenir", any("TTK m. 22 (metin beklenen içerikle uyuşmuyor" in x for x in sm["iz"]))
    t("sözleşme tablo sütun", "İlgili olabilecek hükümler" in sm["tablo"].columns and "📖" in sm["md"] and "mevzuat tablosundan" in sm["md"])
    t("sözleşme mevsiz eski", "İlgili olabilecek hükümler" not in sozlesme_ajani(ornek)["tablo"].columns)
    am = arama_ajani(ar, "işçinin kıdem tazminatı alacağı", k=5, mev=mev)
    t("arama madde metni", "✓ <b>TBK m. 438</b>" in am["md"] and "5 kararda" in am["md"] and "⚠ **HMK 344**" in am["md"]
      and "madde veri setinde yok" in am["md"])
    kd = karar_madde_md(mev, sahte.assign(son_metin=["6098 sayılı Türk Borçlar Kanunu'nun 179. maddesi"] * 60), 0)
    t("karar maddeleri", "TBK m. 179" in kd and "TBK m. 438" in kd and "HMK 344" in kd)
    t("karar maddesi yok", "bulunamadı" in karar_madde_md(mev, sahte.assign(atif=[""] * 60), 0))
    t("v1 taslak geriye uyum", "TBK 438 (" in taslak_ajani(ar, "dava dilekçesi", "", "A", "B", "Kıdem", "işçi kıdem tazminatı", "", k=3)["taslak"])
    if verbose:
        print(f"lexagent_agents {AGENTS_SURUM}: selftest GEÇTİ")
    return True

if __name__ == "__main__":
    selftest()