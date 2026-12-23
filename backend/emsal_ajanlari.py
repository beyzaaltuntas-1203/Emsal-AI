"""emsal_ajanlari.py - EmsalAI Ajan 1 (Olay Analiz) ve Ajan 2 (Sorgu Planlayıcı).

İkisi de önce LLM'i (llm_saglayici) dener; LLM yoksa ya da bozuk yanıt verirse kural tabanlı yedeğe düşer.
LLM'in çıktısına güvenilmez: alan, kanun filtresi, sayı sınırları ve kapsam kararı kodda yeniden doğrulanır.
Her sonuçta 'kaynak' alanı ('llm:<saglayici>' ya da 'kural') ajan izinde gösterilmek üzere bulunur.
"""
import re

import kapsam
import llm_saglayici

MAKS_SORU = 2          # Ajan 1'in kullanıcıya soracağı en çok soru (bir turda)
MAKS_TUR = 2           # en çok kaç soru-cevap turu; sonrasında eldeki bilgiyle devam edilir
MAKS_ALT_SORU = 4

ALAN_ADI = {"is": "iş hukuku", "borclar": "borçlar hukuku", "anayasa": "Anayasa / temel haklar", "aile": "aile hukuku"}
KANUN_ADI = {4857: "4857 sayılı İş Kanunu", 1475: "1475 sayılı (eski) İş Kanunu - kıdem tazminatı m.14",
             7036: "7036 sayılı İş Mahkemeleri Kanunu", 6098: "6098 sayılı Türk Borçlar Kanunu",
             2709: "2709 sayılı Türkiye Cumhuriyeti Anayasası", 4721: "4721 sayılı Türk Medeni Kanunu",
             6100: "6100 sayılı Hukuk Muhakemeleri Kanunu"}
VARSAYILAN_KANUN = {"is": [4857, 1475, 7036], "borclar": [6098], "anayasa": [2709], "aile": [4721]}
KRITIK_BILGI = {
    "is": ["işçinin işe başlama tarihi / çalışma süresi", "iş sözleşmesinin kim tarafından, hangi tarihte ve hangi gerekçeyle sona erdirildiği",
           "iş sözleşmesinin türü (belirli / belirsiz süreli)", "talep edilen hak ya da alacak"],
    "borclar": ["sözleşmenin türü ve tarihi", "uyuşmazlığın konusu (bedel, tahliye, tazminat vb.)", "tarafların sıfatı", "talep"],
    "anayasa": ["ihlal edildiği ileri sürülen hak", "ilgili kamu işlemi ya da mahkeme kararı ve tarihi", "iç hukuk yollarının tüketilip tüketilmediği"],
    "aile": ["evlilik tarihi ve evliliğin sona erme durumu", "müşterek çocuk var mı, yaşları", "talep (boşanma, nafaka, velayet, mal rejimi)"],
}
_ANAYASA_RE = re.compile(
    r"anayasa|temel\s+hak|bireysel\s+başvuru|anayasa\s+mahkemesi|\baym\b"
    r"|makul\s+sürede\s+yargılanma|adil\s+yargılanma|ifade\s+özgürlüğ|basın\s+özgürlüğ"
    r"|mülkiyet\s+hakkı.{0,20}ihlal|kişi\s+hürriyeti|hak\s+ihlal"
)


def _s(x, maks=600):
    return re.sub(r"\s+", " ", str(x or "")).strip()[:maks]


def _liste(x, maks, uz=300):
    if not isinstance(x, list):
        return []
    return [s for s in (_s(i, uz) for i in x) if s][:maks]


def _int_liste(x):
    out = []
    for i in x if isinstance(x, list) else []:
        try:
            out.append(int(i))
        except (TypeError, ValueError):
            pass
    return out


# ============================== Ajan 1: Olay Analiz ==============================
SISTEM_ANALIZ = (
    "Sen bir hukuki olay analiz asistanısın. Kullanıcının günlük dille anlattığı olayı yapılandırırsın. "
    "YALNIZCA kullanıcının yazdığı bilgileri kullan; yazılmayan tarih, isim, tutar ya da olguyu ASLA uydurma, bilinmeyeni boş bırak. "
    "Hukuki sonuç, kazanma ihtimali ya da tavsiye verme. 'alan' değeri şunlardan biri olmalı:\n"
    "- is: İşçi-işveren uyuşmazlıkları, kıdem/ihbar tazminatı, fazla mesai, ödenmemiş işçi ücreti, işe iade, haksız fesih.\n"
    "- borclar: Kira sözleşmesi, kira tespiti/artışı, tahliye, sözleşme alacakları, haksız fiil, maddi/manevi tazminat.\n"
    "- anayasa: Anayasa Mahkemesi (AYM) bireysel başvurusu, makul sürede yargılanma, adil yargılanma, ifade/özel hayat ihlali.\n"
    "- aile: Boşanma, nafaka, velayet, mal rejimi.\n"
    "- diger: Ceza, vergi, idare gibi yukarıdaki alanlara girmeyen konular.\n"
    "Hukuki analizi değiştirecek KRİTİK bir bilgi eksikse en çok 2 kısa soru yaz; kritik değilse soru sorma. "
    "Kişisel isim, telefon, e-posta, adres veya iletişim bilgisi sorma; yalnızca hukuki değerlendirmeyi değiştirecek olgusal eksikleri sor."
)


def _analiz_istemi(metin, alan_ipucu):
    kritik = "; ".join(KRITIK_BILGI.get(alan_ipucu, [])) if alan_ipucu else ""
    return (f"OLAY:\n{metin}\n\n"
            "Şu JSON şemasıyla yanıtla: {\"alan\": \"is|borclar|anayasa|aile|diger\", \"ozet\": \"2-3 cümle\", "
            "\"taraflar\": [\"...\"], \"olgular\": [\"...\"], \"tarihler\": [\"...\"], \"talep\": \"...\", "
            "\"eksik_bilgiler\": [{\"soru\": \"...\", \"neden\": \"...\"}]}"
            + (f"\nBu alanda genellikle kritik olanlar: {kritik}." if kritik else ""))


def _alan_kural(metin):
    bul = kapsam.metin_alanlari(metin, {"is", "borclar", "aile"})
    for a in ("is", "borclar", "aile"):
        if a in bul:
            return a
    return "anayasa" if _ANAYASA_RE.search(kapsam.tr_kucuk(metin)) else "diger"


def _analiz_kural(metin):
    cumleler = [c.strip() for c in re.split(r"(?<=[.!?])\s+", metin) if c.strip()]
    return {"alan": _alan_kural(metin), "ozet": _s(" ".join(cumleler[:3]), 400), "taraflar": [], "olgular": [_s(c, 300) for c in cumleler[:6]],
            "tarihler": [], "talep": "", "eksik_bilgiler": [], "kaynak": "kural"}


def olay_analiz(olay, cevaplar=None, tur=0, json_fn=None):
    """olay: kullanıcı metni. cevaplar: [(soru, cevap), ...] önceki turlardan. tur: şimdiye kadarki soru turu sayısı.
    Döner: dict(durum='tamam'|'soru_gerekli'|'kapsam_disi', alan, ozet, taraflar, olgular, tarihler, talep, eksik_bilgiler, mesaj, kaynak)."""
    json_fn = json_fn or llm_saglayici.json_uret
    metin = _s(olay, 4000)
    if cevaplar:
        metin += "\n\nKullanıcının ek cevapları:\n" + "\n".join(f"- {_s(s, 200)}: {_s(c, 300)}" for s, c in cevaplar)
    try:
        d, ad = json_fn(_analiz_istemi(metin, _alan_kural(metin)), SISTEM_ANALIZ, ("alan", "ozet"))
        kaynak, llm_hata = f"llm:{ad}", ""
    except llm_saglayici.LLMYok as e:
        d, kaynak, llm_hata = _analiz_kural(metin), "kural", _s(e, 180)
    ham_alan = str(d.get("alan", "diger")).strip().lower()
    if ham_alan not in ALAN_ADI and ham_alan != "diger":
        alan = "diger"
    else:
        alan = ham_alan
        kural_alan = _alan_kural(metin)
        if alan != "anayasa" and _ANAYASA_RE.search(kapsam.tr_kucuk(metin)):
            alan = "anayasa"
        elif alan == "diger" and kural_alan in kapsam.AKTIF_ALANLAR:
            alan = kural_alan
        elif alan == "borclar":
            bulunan = kapsam.metin_alanlari(metin, {"is", "borclar"})
            if "is" in bulunan and "borclar" not in bulunan:
                alan = "is"
    sonuc = {"alan": alan, "ozet": _s(d.get("ozet"), 500), "taraflar": _liste(d.get("taraflar"), 6, 120),
             "olgular": _liste(d.get("olgular"), 10), "tarihler": _liste(d.get("tarihler"), 8, 120), "talep": _s(d.get("talep"), 300),
             "kaynak": kaynak, "llm_hata": llm_hata}
    sorular = []
    for e in d.get("eksik_bilgiler") or []:
        if isinstance(e, dict) and _s(e.get("soru")):
            sorular.append({"soru": _s(e["soru"], 250), "neden": _s(e.get("neden"), 250)})
    sonuc["eksik_bilgiler"] = sorular[:MAKS_SORU]
    # kapsam kararı LLM'e bırakılmaz
    if alan not in kapsam.AKTIF_ALANLAR:
        sonuc.update(durum="kapsam_disi", eksik_bilgiler=[],
                     mesaj="Bu olay şu an sistemin kapsamı dışında. Kapsam: " + ", ".join(ALAN_ADI[a] for a in sorted(kapsam.AKTIF_ALANLAR)) + ".")
    elif sonuc["eksik_bilgiler"] and tur < MAKS_TUR:
        sonuc.update(durum="soru_gerekli", mesaj="Daha doğru bir analiz için birkaç bilgiye ihtiyaç var.")
    else:
        sonuc.update(durum="tamam", mesaj="", eksik_bilgiler=sonuc["eksik_bilgiler"] if tur >= MAKS_TUR else [])
    return sonuc


# ============================== Ajan 2: Sorgu Planlayıcı ==============================
SISTEM_PLAN = (
    "Sen bir hukuki araştırma planlayıcısısın. Olayı, mevzuat ve emsal karar araması yapılacak alt hukuki sorulara ayırırsın. "
    "Yalnızca verilen olay bilgisine dayan, olmayan olgu ekleme. Arama sorguları kısa ve Türkçe olmalı; mevzuat sorguları kavram ve madde konusunu, "
    "emsal sorguları uyuşmazlığın olgusal özetini içermeli. 'kanun_filtre' yalnızca verilen listedeki kanun numaralarından seçilmeli."
)


def _plan_istemi(olay, izinli, geri_bildirim):
    kanunlar = "\n".join(f"- {n}: {KANUN_ADI.get(n, '')}" for n in izinli)
    ek = ""
    if geri_bildirim:
        ek = ("\n\nÖNCEKİ DENEME BAŞARISIZ OLDU. Doğrulayıcının notları:\n" + "\n".join(f"- {_s(g, 250)}" for g in geri_bildirim) +
              "\nBu kez sorguları farklı kavram ve ifadelerle yeniden kur.")
    return (f"OLAY ÖZETİ: {olay.get('ozet', '')}\nOLGULAR: {'; '.join(olay.get('olgular', []))}\nTALEP: {olay.get('talep', '')}\n"
            f"ALAN: {ALAN_ADI.get(olay.get('alan'), olay.get('alan'))}\n\nİZİNLİ KANUNLAR:\n{kanunlar}{ek}\n\n"
            f"En çok {MAKS_ALT_SORU} alt soru üret. JSON şeması: {{\"alt_sorular\": [{{\"soru\": \"...\", \"mevzuat_sorgulari\": [\"...\"], "
            "\"emsal_sorgulari\": [\"...\"], \"anahtar_kavramlar\": [\"...\"], \"kanun_filtre\": [4857], \"yil_min\": null}]}")


def _plan_kural(olay):
    o = _s(olay.get("ozet") or " ".join(olay.get("olgular", [])), 300)
    return {"alt_sorular": [{"soru": _s(olay.get("talep") or o, 250), "mevzuat_sorgulari": [o], "emsal_sorgulari": [o],
                             "anahtar_kavramlar": [], "kanun_filtre": [], "yil_min": None}], "kaynak": "kural"}


def sorgu_planla(olay, geri_bildirim=None, json_fn=None):
    """olay: olay_analiz çıktısı. geri_bildirim: Doğrulayıcı'nın başarısızlık notları (yeniden deneme turunda)."""
    json_fn = json_fn or llm_saglayici.json_uret
    alan = olay.get("alan", "diger")
    izinli = kapsam.kanunlar()
    try:
        d, ad = json_fn(_plan_istemi(olay, izinli, geri_bildirim), SISTEM_PLAN, ("alt_sorular",))
        kaynak = f"llm:{ad}"
    except llm_saglayici.LLMYok:
        d, kaynak = _plan_kural(olay), "kural"
    alt = []
    for a in (d.get("alt_sorular") or [])[:MAKS_ALT_SORU] if isinstance(d.get("alt_sorular"), list) else []:
        if not isinstance(a, dict) or not _s(a.get("soru")):
            continue
        try:
            yil = int(a.get("yil_min")) if a.get("yil_min") not in (None, "") else None
        except (TypeError, ValueError):
            yil = None
        alt.append({"soru": _s(a["soru"], 250), "mevzuat_sorgulari": _liste(a.get("mevzuat_sorgulari"), 3, 200),
                    "emsal_sorgulari": _liste(a.get("emsal_sorgulari"), 3, 200), "anahtar_kavramlar": _liste(a.get("anahtar_kavramlar"), 6, 60),
                    "kanun_filtre": [n for n in _int_liste(a.get("kanun_filtre")) if n in izinli],
                    "yil_min": yil if yil and 1990 <= yil <= 2100 else None})
    if not alt:
        alt, kaynak = _plan_kural(olay)["alt_sorular"], "kural"
    tum = kapsam.tr_kucuk(" ".join([olay.get("ozet", ""), olay.get("talep", ""), " ".join(olay.get("olgular", []))] + [a["soru"] for a in alt]))
    for a in alt:
        if not a["kanun_filtre"]:
            a["kanun_filtre"] = [n for n in VARSAYILAN_KANUN.get(alan, []) if n in izinli]
        # kıdem tazminatı 4857'de değil 1475 m.14'tedir: sözcük araması bunu kaçırdığı için kodda garantiye alınır
        if "kıdem" in tum and 1475 in izinli:
            if 1475 not in a["kanun_filtre"]:
                a["kanun_filtre"].append(1475)
            sorgu = "1475 sayılı İş Kanunu 14. madde kıdem tazminatı"
            if sorgu not in a["mevzuat_sorgulari"] and "kıdem" in kapsam.tr_kucuk(a["soru"] + " " + " ".join(a["mevzuat_sorgulari"])):
                a["mevzuat_sorgulari"] = a["mevzuat_sorgulari"][:2] + [sorgu]
        if "ihbar" in tum and 4857 in izinli:
            if 4857 not in a["kanun_filtre"]:
                a["kanun_filtre"].append(4857)
            sorgu_ihbar = "4857 sayılı İş Kanunu 17. madde süreli fesih bildirim"
            if sorgu_ihbar not in a["mevzuat_sorgulari"] and "ihbar" in kapsam.tr_kucuk(a["soru"] + " " + " ".join(a["mevzuat_sorgulari"])):
                a["mevzuat_sorgulari"] = a["mevzuat_sorgulari"][:2] + [sorgu_ihbar]
    return {"alt_sorular": alt, "kaynak": kaynak}


# ============================== Kendi kendini test (LLM gerekmez) ==============================
def selftest(verbose=True):
    ok = []

    def t(ad, k):
        ok.append(bool(k))
        if verbose:
            print(("OK  " if k else "HATA"), ad)

    def yok(*a, **k):
        raise llm_saglayici.LLMYok("test")
    olay = "Üç yıldır çalıştığım işyerinden haber vermeden çıkarıldım. Kıdem tazminatımı istiyorum."
    r = olay_analiz(olay, json_fn=yok)
    t("yedek analiz: alan iş, soru yok", r["alan"] == "is" and r["durum"] == "tamam" and r["kaynak"] == "kural")
    r = olay_analiz("Hırsızlık suçundan yargılanıyorum", json_fn=yok)
    t("kapsam dışı (ceza)", r["durum"] == "kapsam_disi" and "iş hukuku" in r["mesaj"])
    r = olay_analiz("Eşimle boşanmak ve nafaka istiyorum", json_fn=yok)
    t("aile kapalıyken kapsam dışı", r["alan"] == "aile" and r["durum"] == "kapsam_disi")

    sahte = {"alan": "is", "ozet": "İşçi haksız çıkarıldı", "taraflar": ["işçi", "işveren"], "olgular": ["3 yıl çalıştı"],
             "tarihler": [], "talep": "kıdem tazminatı",
             "eksik_bilgiler": [{"soru": "Çıkış tarihi nedir?", "neden": "zamanaşımı"}, {"soru": "Sözleşme türü?", "neden": ""}, {"soru": "Üçüncü?", "neden": ""}]}
    r = olay_analiz(olay, json_fn=lambda *a, **k: (dict(sahte), "fake"))
    t("llm: en çok 2 soru + soru_gerekli", r["durum"] == "soru_gerekli" and len(r["eksik_bilgiler"]) == 2 and r["kaynak"] == "llm:fake")
    r = olay_analiz(olay, cevaplar=[("Çıkış tarihi?", "1 Mart")], tur=2, json_fn=lambda *a, **k: (dict(sahte), "fake"))
    t("tur sınırı: soru sormayı bırakır", r["durum"] == "tamam")
    kotu = dict(sahte, alan="uzay_hukuku")
    t("geçersiz alan -> diger -> kapsam dışı", olay_analiz(olay, json_fn=lambda *a, **k: (kotu, "fake"))["durum"] == "kapsam_disi")
    t("kira diger dönse de borclar'a kurtarılır", olay_analiz("Ev sahibi kira bedelini artırdı", json_fn=lambda *a, **k: (dict(sahte, alan="diger"), "fake"))["alan"] == "borclar")
    t("fazla mesai borclar dönse de is'e kurtarılır", olay_analiz("İşyerinde fazla mesai ücretim ödenmedi", json_fn=lambda *a, **k: (dict(sahte, alan="borclar"), "fake"))["alan"] == "is")
    t("AYM borclar dönse de anayasa'ya kurtarılır", olay_analiz("Alacak davası 9 yıldır sürüyor, AYM bireysel başvuru yapmak istiyorum", json_fn=lambda *a, **k: (dict(sahte, alan="borclar"), "fake"))["alan"] == "anayasa")

    ol = {"alan": "is", "ozet": "İşçi 3 yıl çalıştıktan sonra çıkarıldı", "olgular": ["ihbar yapılmadı"], "talep": "kıdem tazminatı"}
    p = sorgu_planla(ol, json_fn=yok)
    a0 = p["alt_sorular"][0]
    t("yedek plan + kıdem koruması (1475)", p["kaynak"] == "kural" and 1475 in a0["kanun_filtre"] and any("1475" in q for q in a0["mevzuat_sorgulari"]))
    llm_plan = {"alt_sorular": [{"soru": "Haklı fesih var mı?", "mevzuat_sorgulari": ["haklı nedenle fesih"], "emsal_sorgulari": ["işçinin devamsızlığı"],
                                 "anahtar_kavramlar": ["fesih"], "kanun_filtre": [4857, 5237, "6098"], "yil_min": "2015"},
                                {"soru": ""}, "bozuk"]}
    p = sorgu_planla(ol, json_fn=lambda *a, **k: (llm_plan, "fake"))
    a0 = p["alt_sorular"][0]
    t("llm planı temizlenir (izinsiz kanun atılır, boş soru elenir)", len(p["alt_sorular"]) == 1 and 5237 not in a0["kanun_filtre"]
      and 6098 in a0["kanun_filtre"] and a0["yil_min"] == 2015)
    p = sorgu_planla(ol, json_fn=lambda *a, **k: ({"alt_sorular": "bozuk"}, "fake"))
    t("bozuk plan -> yedek", p["kaynak"] == "kural" and p["alt_sorular"])
    gorulen = {}

    def yakala(istem, sistem="", gerekli=()):
        gorulen["istem"] = istem
        return {"alt_sorular": [{"soru": "x"}]}, "fake"
    sorgu_planla(ol, geri_bildirim=["Esas no bulunamadı"], json_fn=yakala)
    t("geri bildirim istemde", "Esas no bulunamadı" in gorulen["istem"] and "yeniden kur" in gorulen["istem"])
    assert all(ok), "emsal_ajanlari selftest başarısız"
    return True


if __name__ == "__main__":
    selftest()
