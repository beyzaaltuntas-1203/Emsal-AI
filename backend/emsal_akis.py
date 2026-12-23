"""emsal_akis.py - EmsalAI ajan akışı: Ajan 3 (Mevzuat), 4 (Emsal/AYM), 5 (Doğrulayıcı), 6 (Rapor Yazar) ve geri dönüş döngüsü.

Ajan 1-2 emsal_ajanlari.py'de. Bu modül mevcut arama altyapısını (lexagent_*) kullanır:
    akis = Akis(ars, mev, aym_df=aym_df, aym_bm25=aym_bm25)
    s = akis.calistir("olay metni")  # -> dict(durum='tamam'|'yetersiz'|'kapsam_disi'|'soru_gerekli', ...)
Soru gerekirse arayüz cevapları alıp calistir(olay, cevaplar=[(soru, cevap), ...], tur=1) ile yeniden çağırır.

Güvenlik ilkeleri (rapordaki "veri uydurma riskini sınırla" iddiasının karşılığı):
  * LLM'e giden karar metinleri kişisel veri maskelemesinden geçer.
  * Rapordaki kaynak listesini LLM değil KOD yazar; yalnızca doğrulanmış kaynaklar listelenir.
  * LLM özeti: esas/karar no, kanun maddesi atfı ve tırnak içi alıntı deterministik olarak denetlenir; geçemezse kararın
    kendi metninden alınan LLM'siz alıntı gösterilir.
  * Rapor metninde yüzde olasılık, kesin hüküm dili ya da doğrulanamayan atıf varsa rapor bir kez yeniden istenir, olmazsa şablon rapor verilir.
  * Yeterli ilgili emsal bulunamazsa (en çok MAKS_DENEME deneme) sistem durur: 'yeterli emsal bulunamadı'.
"""
import re

import numpy as np

import emsal_ajanlari as ea
import kapsam
import lexagent_agents as ag
import lexagent_aym as am
import lexagent_core as lx
import lexagent_mevzuat as mz
import llm_saglayici

MIN_EMSAL, MIN_MADDE, MAKS_DENEME = 2, 1, 3
K_EMSAL, K_ADAY, K_MADDE = 5, 5, 6
UYARI = "Bu rapor hukuki tavsiye değildir; bir karar destek çıktısıdır. Nihai değerlendirme için bir avukata danışılmalıdır."

_YUZDE = re.compile(r"%\s*\d|\d\s*%|yüzde\s*\d", re.I)
_KESIN = re.compile(r"kesinlikle|mutlaka|garanti|kazanacak|kaybedecek|şüphesiz", re.I)
_TIRNAK = re.compile(r"[\"“«]([^\"”»]{12,})[\"”»]")

SISTEM_MADDE = ("GÖREV=MADDE. Sen bir mevzuat denetçisisin. Verilen kanun maddelerinden hangilerinin olaydaki hukuki sorularla DOĞRUDAN ilgili olduğunu belirle. "
                "Yalnızca verilen madde metnine dayan; metinde olmayan hüküm yazma, madde numarası uydurma.")
SISTEM_OZET = ("GÖREV=OZET. Sen bir emsal karar özetleyicisisin. Her karar için YALNIZCA verilen metne dayanarak 2-3 cümlelik özet ve olayla neden benzer olduğunu anlatan "
               "1 cümle yaz. Metinde olmayan olgu, kişi adı, esas/karar numarası ya da kanun maddesi yazma. Tırnak içi alıntı yapacaksan metinden birebir al. "
               "Karar olayla ilgili değilse 'ilgili' alanını false yap.")
SISTEM_DOGRULA = ("GÖREV=DOGRULA. Sen bir doğrulayıcısın. Her özetin, verilen karar metni tarafından DESTEKLENİP desteklenmediğini kontrol et. "
                  "Özette metinde bulunmayan bir olgu ya da sonuç varsa destekleniyor=false yaz.")
SISTEM_RAPOR = ("GÖREV=RAPOR. Sen bir hukuki karar destek raporu yazarsın. YALNIZCA verilen doğrulanmış kaynaklara dayan. İhtimal dili kullan ('olabilir', 'değerlendirilebilir'); "
                "yüzde, kesin sonuç, kazanma ya da kaybetme tahmini verme. Emsal anarken künyeyi (E. yyyy/n, K. yyyy/n veya B. yyyy/n) aynen yaz; kanun maddelerini '4857 sayılı Kanun m. 17' biçiminde yaz ('4857/17' yazma); verilmeyen karar, esas/karar numarası ya da kanun maddesi anma.")


def _s(x, n=600):
    return re.sub(r"\s+", " ", str(x if x is not None else "")).strip()[:n]


def _norm(t):
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", lx.tr_lower(str(t)))).strip()


def _num(x):
    return re.findall(r"\d+", str(x))


class Akis:
    def __init__(self, ars, mev, alanlar=None, json_fn=None, metin_fn=None, aym_df=None, aym_bm25=None):
        self.ars, self.mev, self.df = ars, mev, ars.df
        self.aym_df = aym_df.reset_index(drop=True) if aym_df is not None else None
        self.aym_bm25 = aym_bm25
        self.json_fn = json_fn or llm_saglayici.json_uret
        self.metin_fn = metin_fn or llm_saglayici.uret
        etiket = kapsam.yargitay_etiketle(self.df, alanlar)
        self.kapsam_idx = {i for i, e in enumerate(etiket) if e}

    # ---------------------------------- Ajan 3: Mevzuat ----------------------------------
    def madde_ajani(self, olay, plan, iz):
        adaylar, gorulen = [], set()
        for a in plan["alt_sorular"]:
            for q in (a["mevzuat_sorgulari"] or [a["soru"]]):
                dogrudan = []
                dm = ag._dogrudan_madde(q)
                if dm:
                    dogrudan.append((dm[0], dm[2], dm[1]))
                for _, no, madde in mz.metinden_atiflar(q):
                    dogrudan.append((no, madde, "madde"))
                for kanun, madde, tur in dogrudan:
                    g = self.mev.getir(kanun, madde, tur)
                    if g["bulundu"] and not g.get("islenmis"):
                        anahtar = (int(g["kanun_no"]), g["tur"], g["madde_no"])
                        if anahtar not in gorulen:
                            gorulen.add(anahtar)
                            adaylar.append({"kisa": g["kisa"], "kanun_no": anahtar[0], "madde_no": g["madde_no"], "tur": g["tur"], "baslik": g["baslik"],
                                            "metin": g["metin"], "url": g.get("url", ""), "not": "", "ilgili": None})
                r = ag.mevzuat_ajani(self.mev, q, k=4, kanunlar=a["kanun_filtre"] or None)
                for i in r["idx"]:
                    row = self.mev.df.iloc[i]
                    anahtar = (int(row["kanun_no"]), row["tur"], row["madde_no"])
                    if anahtar in gorulen:
                        continue
                    gorulen.add(anahtar)
                    g = self.mev.getir(anahtar[0], anahtar[2], anahtar[1])     # tablodan yeniden okuyup doğrula
                    if g["bulundu"] and not g.get("islenmis") and g["metin"] == row["metin"]:
                        adaylar.append({"kisa": g["kisa"], "kanun_no": anahtar[0], "madde_no": g["madde_no"], "tur": g["tur"], "baslik": g["baslik"],
                                        "metin": g["metin"], "url": g.get("url", ""), "not": "", "ilgili": None})
        adaylar = adaylar[:K_MADDE * 2]
        iz.append(f"Ajan 3 Mevzuat: {len(adaylar)} aday madde bulundu ve tablodan doğrulandı")
        if not adaylar:
            return []
        liste = "\n".join(f"[M{j}] {m['kisa']} ({m['baslik']}): {_s(m['metin'], 500)}" for j, m in enumerate(adaylar, 1))
        istem = f"OLAY: {olay['ozet']}\nTALEP: {olay['talep']}\n\nADAY MADDELER:\n{liste}\n\nJSON: {{\"maddeler\": [{{\"no\": 1, \"ilgili\": true, \"not\": \"olayla bağlantı, 1 cümle\"}}]}}"
        try:
            d, ad = self.json_fn(istem, SISTEM_MADDE, ("maddeler",))
            for e in d.get("maddeler") or []:
                try:
                    m = adaylar[int(e["no"]) - 1]
                except (KeyError, ValueError, IndexError, TypeError):
                    continue
                m["ilgili"], m["not"] = bool(e.get("ilgili")), _s(e.get("not"), 250)
            secilen = [m for m in adaylar if m["ilgili"] is not False]
            iz.append(f"Ajan 3 Mevzuat [llm:{ad}]: {len(secilen)}/{len(adaylar)} madde olayla ilgili bulundu")
        except llm_saglayici.LLMYok:
            secilen = adaylar
            iz.append("Ajan 3 Mevzuat [kural]: ilgililik LLM ile değerlendirilemedi, adaylar sıralı gösteriliyor")
        return secilen[:K_MADDE]

    # ---------------------------------- Ajan 4: Emsal (Yargıtay + AYM) ----------------------------------
    def _aym_ara(self, sorgu, k=8, haric=(), yil_min=None):
        if self.aym_df is None or self.aym_bm25 is None:
            return []
        skorlar = self.aym_bm25.skor(lx.tokenize(sorgu))
        haric_set = set(haric)
        aday = []
        for i in np.argsort(-skorlar):
            i = int(i)
            if skorlar[i] <= 0:
                break
            if i in haric_set:
                continue
            if yil_min and int(self.aym_df["year"].iat[i]) < int(yil_min):
                continue
            aday.append(i)
            if len(aday) >= k:
                break
        return aday

    def emsal_bul(self, plan, haric=(), alan=None):
        """Döner: [('yargitay'|'aym', idx), ...]"""
        haric_yar = [i for t, i in haric if t == "yargitay"] if haric and isinstance(next(iter(haric)), tuple) else list(haric)
        haric_aym = [i for t, i in haric if t == "aym"] if haric and isinstance(next(iter(haric)), tuple) else []
        if alan == "anayasa" and self.aym_df is not None and self.aym_bm25 is not None:
            aym_listeler = []
            for a in plan["alt_sorular"]:
                for q in (a["emsal_sorgulari"] or [a["soru"]]):
                    aym_listeler.append(self._aym_ara(q, k=40, haric=haric_aym, yil_min=a["yil_min"]))
            if aym_listeler:
                sec = [("aym", i) for i, _ in lx.rrf(aym_listeler)[:K_ADAY]]
                if sec:
                    return sec
        listeler = []
        for a in plan["alt_sorular"]:
            for q in (a["emsal_sorgulari"] or [a["soru"]]):
                idx = [i for i, _ in self.ars.arama.ara(q, k=80, haric=haric_yar, havuz=400) if i in self.kapsam_idx]
                if a["yil_min"]:
                    idx = [i for i in idx if int(self.df["year"].iat[i]) >= a["yil_min"]]
                listeler.append(idx)
        return [("yargitay", i) for i, _ in lx.rrf(listeler)[:K_ADAY]] if listeler else []

    def _kaynak_metni(self, i):
        r = self.df.iloc[i]
        t = ag.alinti_temizle(r["ret_metni"]) + " " + ag.lx_s(r.get("son_metin", ""))
        return ag.kisisel_veri_maskele(re.sub(r"\s+", " ", t)).strip()

    def _aym_kaynak_metni(self, i):
        r = self.aym_df.iloc[i]
        parcalar = [ag.lx_s(r.get("konu", "")), ag.lx_s(r.get("olay", ""))]
        if ag.lx_s(r.get("haklar", "")):
            parcalar.append("İhlal edilen haklar: " + ag.lx_s(r.get("haklar", "")))
        if ag.lx_s(r.get("hukum_ozet", "")):
            parcalar.append("Hüküm: " + ag.lx_s(r.get("hukum_ozet", ""))[:400])
        return ag.kisisel_veri_maskele(re.sub(r"\s+", " ", " ".join(parcalar))).strip()

    def _alinti_ozeti(self, kaynak):
        return _s(kaynak, 320) + " …"

    def emsal_ajani(self, olay, aday, iz):
        """Aday kararlardan özet + ilgililik (Ajan 4) ve deterministik/LLM doğrulama (Ajan 5). Döner: (kabul, red[((kaynak_turu, idx), neden)])."""
        if not aday:
            return [], []
        ogeler = []
        for oge in aday:
            tur, i = oge if isinstance(oge, tuple) else ("yargitay", oge)
            if tur == "aym":
                r = self.aym_df.iloc[i]
                kay = self._aym_kaynak_metni(i)
                tarih = str(r.get("karar_tarihi", "") or "")[:10]
                bolum = _s(r.get("court", ""), 60)
                kunye = "AYM" + (f" {bolum}" if bolum else "") + f", B. {r['esas_no']}" + (f", T. {tarih}" if tarih else "")
                sonuc = am.SONUC_ADI.get(r["sonuc"], r["sonuc"])
                izinli = {_s(r["esas_no"], 30)}
            else:
                r = self.df.iloc[i]
                kay = self._kaynak_metni(i)
                kunye = ag.kunye(self.df, i)
                sonuc = ag.SONUC_ADI.get(r["sonuc"], r["sonuc"])
                izinli = {_s(r["esas_no"], 30), _s(r["karar_no"], 30)}
            ogeler.append({"kaynak_turu": tur, "idx": i, "kunye": kunye, "sonuc": sonuc, "kaynak": kay,
                           "izinli": izinli, "ozet": self._alinti_ozeti(kay),
                           "neden": "Sözcük ve anlam benzerliğiyle getirildi.", "ilgili": None, "ozet_turu": "alinti", "not": ""})
        liste = "\n\n".join(f"[E{j}] KÜNYE: {o['kunye']}\nMETİN: {_s(o['kaynak'], 600)}" for j, o in enumerate(ogeler, 1))
        istem = (f"OLAY: {olay['ozet']}\nOLGULAR: {'; '.join(olay['olgular'])}\nTALEP: {olay['talep']}\n\nKARARLAR:\n{liste}\n\n"
                 "JSON: {\"ozetler\": [{\"no\": 1, \"ozet\": \"...\", \"neden_benzer\": \"...\", \"ilgili\": true}]}")
        red = []
        try:
            d, ad = self.json_fn(istem, SISTEM_OZET, ("ozetler",))
            for e in d.get("ozetler") or []:
                try:
                    no_m = re.search(r"\d+", str(e["no"]))
                    if not no_m:
                        continue
                    o = ogeler[int(no_m.group()) - 1]
                except (KeyError, ValueError, IndexError, TypeError):
                    continue
                if _s(e.get("ozet")):
                    o["ozet"], o["neden"], o["ozet_turu"] = _s(e["ozet"], 700), _s(e.get("neden_benzer"), 300) or o["neden"], "llm"
                o["ilgili"] = bool(e.get("ilgili", True))
            iz.append(f"Ajan 4 Emsal [llm:{ad}]: {len(ogeler)} aday karar özetlendi")
        except llm_saglayici.LLMYok as e:
            iz.append(f"Ajan 4 Emsal [kural]: LLM kullanılamadı ({_s(e, 140)}); karar metninden alıntı gösteriliyor, ilgililik doğrulanamadı")

        # ---- Ajan 5: deterministik denetim
        for o in ogeler:
            if o["ozet_turu"] != "llm":
                continue
            metin = o["ozet"] + " " + o["neden"]
            d = ag.atif_dogrula(metin, o["izinli"], mev=self.mev)
            sorun = []
            if d["dogrulanamayan"]:
                sorun.append("özette kararda olmayan esas/karar no: " + ", ".join(d["dogrulanamayan"]))
            if d["madde_dogrulanamayan"]:
                sorun.append("özette doğrulanamayan madde atfı: " + ", ".join(d["madde_dogrulanamayan"]))
            kay_n = _norm(o["kaynak"])
            for q in _TIRNAK.findall(metin):
                if _norm(q) not in kay_n:
                    sorun.append("tırnak içi ifade kararda birebir yok")
                    break
            if sorun:
                o["ozet"], o["ozet_turu"], o["not"] = self._alinti_ozeti(o["kaynak"]), "alinti", "LLM özeti denetimden geçmedi (" + "; ".join(sorun) + "); karar metninden alıntı gösteriliyor"
                iz.append(f"Ajan 5 Doğrulayıcı: {o['kunye']} → {o['not']}")
        # ---- Ajan 5: LLM ile iddia-metin desteği (yalnızca LLM özetleri için)
        kontrol = [o for o in ogeler if o["ozet_turu"] == "llm"]
        if kontrol:
            liste = "\n\n".join(f"[E{j}] ÖZET: {o['ozet']} {o['neden']}\nKARAR METNİ: {_s(o['kaynak'], 750)}" for j, o in enumerate(ogeler, 1) if o in kontrol)
            try:
                d, ad = self.json_fn(f"{liste}\n\nJSON: {{\"sonuclar\": [{{\"no\": 1, \"destekleniyor\": true, \"neden\": \"\"}}]}}", SISTEM_DOGRULA, ("sonuclar",))
                for e in d.get("sonuclar") or []:
                    try:
                        no_m = re.search(r"\d+", str(e["no"]))
                        if not no_m:
                            continue
                        o = ogeler[int(no_m.group()) - 1]
                    except (KeyError, ValueError, IndexError, TypeError):
                        continue
                    if o["ozet_turu"] == "llm" and e.get("destekleniyor") is False:
                        o["ozet"], o["ozet_turu"] = self._alinti_ozeti(o["kaynak"]), "alinti"
                        o["not"] = "LLM özeti karar metniyle desteklenmedi (" + _s(e.get("neden"), 120) + "); karar metninden alıntı gösteriliyor"
                        iz.append(f"Ajan 5 Doğrulayıcı [llm:{ad}]: {o['kunye']} → {o['not']}")
                iz.append(f"Ajan 5 Doğrulayıcı [llm:{ad}]: iddia-metin desteği {len(kontrol)} özet için sınandı")
            except llm_saglayici.LLMYok:
                iz.append("Ajan 5 Doğrulayıcı: iddia-metin sınaması LLM olmadığı için yapılamadı (deterministik denetimler uygulandı)")
        kabul = []
        for o in ogeler:
            if o["ilgili"] is False:
                red.append(((o["kaynak_turu"], o["idx"]), "olayla ilgisiz bulundu"))
            else:
                kabul.append(o)
        if len(kabul) > K_EMSAL:
            kabul = kabul[:K_EMSAL]
        iz.append(f"Ajan 5 Doğrulayıcı: {len(kabul)} emsal kabul, {len(red)} ilgisiz olarak elendi")
        return kabul, red

    # ---------------------------------- Ajan 6: Rapor ----------------------------------
    def _kaynaklar_md(self, maddeler, emsaller):
        satir = ["**Doğrulanmış kaynaklar**", ""]
        for m in maddeler:
            satir.append(f"- Mevzuat: **{m['kisa']}**" + (f" ({m['baslik']})" if m["baslik"] else "") + " — mevzuat tablosunda metni doğrulandı")
        for e in emsaller:
            satir.append(f"- Emsal: **{e['kunye']}** — sonuç: {e['sonuc']}" + (" — özet LLM'siz alıntıdır" if e["ozet_turu"] == "alinti" else ""))
        return "\n".join(satir)

    def _rapor_sablon(self, olay, maddeler, emsaller):
        p = [f"## Olay özeti\n\n{olay['ozet']}"]
        if olay["olgular"]:
            p.append("**Olgular:** " + "; ".join(olay["olgular"]))
        p.append("## İlgili hükümler\n\n" + ("\n".join(f"- **{m['kisa']}**" + (f" ({m['baslik']})" if m["baslik"] else "") + f": {_s(m['metin'], 300)}"
                                                    + (f" _{m['not']}_" if m["not"] else "") for m in maddeler) or "Madde bulunamadı."))
        p.append("## Emsal kararlar\n\n" + "\n".join(f"- **{e['kunye']}** (sonuç: {e['sonuc']}): {e['ozet']} _{e['neden']}_" for e in emsaller))
        p.append("## Değerlendirme\n\nOlası senaryoların çıkarımı için dil modeli gerekir; bu rapor yalnızca doğrulanmış mevzuat ve emsalleri listeler. "
                 "Kaynakların olaya uygunluğu bir hukukçu tarafından değerlendirilmelidir.")
        return "\n\n".join(p)

    def _rapor_denetle(self, metin, emsaller, maddeler=()):
        izinli = {n for e in emsaller for n in e["izinli"]} | {f"{m['kanun_no']}/{m['madde_no']}" for m in maddeler}
        d = ag.atif_dogrula(metin, izinli, mev=self.mev)
        sorun = []
        if _YUZDE.search(metin):
            sorun.append("yüzde/oran ifadesi var")
        if _KESIN.search(metin):
            sorun.append("kesin hüküm dili var")
        if d["dogrulanamayan"]:
            sorun.append("doğrulanamayan esas/karar no: " + ", ".join(d["dogrulanamayan"]))
        if d["madde_dogrulanamayan"]:
            sorun.append("doğrulanamayan madde atfı: " + ", ".join(d["madde_dogrulanamayan"]))
        return sorun

    def rapor_ajani(self, olay, maddeler, emsaller, iz):
        mad = "\n".join(f"[M{j}] {m['kisa']} ({m['baslik']}): {_s(m['metin'], 600)}" + (f"\n   Not: {m['not']}" if m["not"] else "") for j, m in enumerate(maddeler, 1))
        ems = "\n".join(f"[E{j}] KÜNYE: {e['kunye']} (sonuç: {e['sonuc']})\n   ÖZET: {e['ozet']}\n   NEDEN BENZER: {e['neden']}" for j, e in enumerate(emsaller, 1))
        temel = (f"OLAY ÖZETİ: {olay['ozet']}\nOLGULAR: {'; '.join(olay['olgular'])}\nTARİHLER: {'; '.join(olay['tarihler'])}\nTALEP: {olay['talep']}\n\n"
                 f"DOĞRULANMIŞ MEVZUAT:\n{mad}\n\nDOĞRULANMIŞ EMSAL KARARLAR:\n{ems}\n\n"
                 "Şu bölümlerle yaz (Markdown başlıkları): ## Olgular, ## İlgili hükümler, ## Emsal kararlar, ## Olası senaryolar, ## Eksik bilgiler ve sınırlar.")
        geri = ""
        son_hata = ""
        for deneme in (1, 2):
            try:
                metin, ad = self.metin_fn(temel + geri, SISTEM_RAPOR)
            except llm_saglayici.LLMYok as e:
                son_hata = _s(e, 180)
                iz.append(f"Ajan 6 Rapor Yazar [kural]: LLM kullanılamadı ({son_hata}), şablon rapor üretildi")
                return self._rapor_sablon(olay, maddeler, emsaller), "kural", son_hata
            sorun = self._rapor_denetle(metin, emsaller, maddeler)
            if not sorun:
                iz.append(f"Ajan 6 Rapor Yazar [llm:{ad}]: rapor yazıldı, denetimden geçti (deneme {deneme})")
                return metin.strip(), f"llm:{ad}", ""
            iz.append(f"Ajan 5 Doğrulayıcı: rapor denetimi başarısız (deneme {deneme}): " + "; ".join(sorun))
            izinli_mad = ", ".join(m["kisa"] for m in maddeler) or "yok"
            geri = (f"\n\nÖNCEKİ RAPORUN SORUNLARI: {'; '.join(sorun)}. "
                    f"Hatalı/listede olmayan atıfları çıkar; YALNIZCA şu doğrulanmış maddeleri an: {izinli_mad}. Raporda yüzde/kesin hüküm kullanma ve yeniden yaz.")
        iz.append("Ajan 6 Rapor Yazar: LLM raporu denetimi geçemedi, şablon rapor üretildi")
        return self._rapor_sablon(olay, maddeler, emsaller), "kural", "LLM raporu denetimi geçemedi"

    # ---------------------------------- Akış ----------------------------------
    def calistir(self, olay_metni, cevaplar=None, tur=0):
        iz = []
        olay = ea.olay_analiz(olay_metni, cevaplar, tur, json_fn=self.json_fn)
        hata_not = f" ({olay['llm_hata']})" if olay.get("llm_hata") else ""
        iz.append(f"Ajan 1 Olay Analiz [{olay['kaynak']}]: alan={olay['alan']}, durum={olay['durum']}{hata_not}")
        if olay["durum"] == "kapsam_disi":
            return {"durum": "kapsam_disi", "mesaj": olay["mesaj"], "olay": olay, "iz": iz}
        if olay["durum"] == "soru_gerekli":
            return {"durum": "soru_gerekli", "mesaj": olay["mesaj"], "sorular": olay["eksik_bilgiler"], "olay": olay, "iz": iz}
        geri, haric, maddeler, emsaller = [], set(), [], []
        for deneme in range(1, MAKS_DENEME + 1):
            plan = ea.sorgu_planla(olay, geri or None, json_fn=self.json_fn)
            iz.append(f"Ajan 2 Sorgu Planlayıcı [{plan['kaynak']}] (deneme {deneme}): {len(plan['alt_sorular'])} alt soru")
            maddeler = self.madde_ajani(olay, plan, iz)
            emsaller, red = self.emsal_ajani(olay, self.emsal_bul(plan, haric, alan=olay["alan"]), iz)
            if len(emsaller) >= MIN_EMSAL and len(maddeler) >= MIN_MADDE:
                break
            geri = []
            if len(maddeler) < MIN_MADDE:
                geri.append("İlgili kanun maddesi bulunamadı; mevzuat sorgularını farklı kavramlarla kur.")
            if len(emsaller) < MIN_EMSAL:
                geri.append(f"Yeterli ilgili emsal bulunamadı ({len(emsaller)}/{MIN_EMSAL}); emsal sorgularını olgusal ve farklı ifadelerle yeniden yaz.")
            haric |= set(red_oge for red_oge, _ in red) | {(e["kaynak_turu"], e["idx"]) for e in emsaller}
            iz.append(f"Ajan 5 Doğrulayıcı: yetersiz ({len(maddeler)} madde, {len(emsaller)} emsal) → Ajan 2 ve 4'e geri dönülüyor")
        else:
            iz.append(f"Ajan 5 Doğrulayıcı: {MAKS_DENEME} denemede yeterli kaynak bulunamadı → durduruluyor")
            return {"durum": "yetersiz", "mesaj": "Yeterli emsal bulunamadı. Olayı daha ayrıntılı anlatmayı ya da farklı sözcüklerle yeniden yazmayı deneyin.",
                    "olay": olay, "mevzuat": maddeler, "emsal": emsaller, "iz": iz, "deneme": MAKS_DENEME}
        rapor, kaynak, rapor_hata = self.rapor_ajani(olay, maddeler, emsaller, iz)
        llm_hata = rapor_hata or olay.get("llm_hata", "")
        notlar = [f"- {e['kunye']}: {e['not']}" for e in emsaller if e["not"]]
        if any(e["ilgili"] is None for e in emsaller):
            notlar.append("- Emsallerin olayla ilgililiği dil modeli ile doğrulanamadı; sıralama yalnızca arama benzerliğine dayanır.")
        md = rapor + "\n\n" + self._kaynaklar_md(maddeler, emsaller) + ("\n\n**Denetim notları**\n\n" + "\n".join(notlar) if notlar else "") + "\n\n---\n_" + UYARI + "_"
        return {"durum": "tamam", "rapor_md": md, "rapor_kaynak": kaynak, "llm_hata": llm_hata,
                "olay": olay, "mevzuat": maddeler, "emsal": emsaller, "iz": iz, "deneme": deneme}


# ============================ Kendi kendini test (sahte LLM, sahte mini veri; ağ gerekmez) ============================
def _fixture():
    import pandas as pd
    import lexagent_mevzuat as mz

    def kanun(ad, no, maddeler):
        return f"{ad}\nKanun Numarası : {no}\nKabul Tarihi : 1/1/2011\n" + "".join(f"{b}\nMADDE {n}- {m}\n" for n, b, m in maddeler)
    metinler = [
        kanun("İŞ KANUNU", 4857, [("17", "Süreli fesih", "Belirsiz süreli iş sözleşmelerinin feshinden önce durumun diğer tarafa bildirilmesi gerekir."),
                                  ("25", "Haklı nedenle derhal fesih", "İşçi ya da işveren haklı nedenle iş sözleşmesini derhal feshedebilir.")]),
        kanun("İŞ KANUNU", 1475, [("14", "Kıdem tazminatı", "İşçinin kıdem tazminatına hak kazanması için aynı işverene bağlı en az bir yıl çalışmış olması şarttır.")]),
        kanun("TÜRK BORÇLAR KANUNU", 6098, [("438", "Hizmet", "Deneme hizmet sözleşmesi maddesi.")]),
        kanun("TÜRKİYE CUMHURİYETİ ANAYASASI", 2709, [("36", "Hak arama hürriyeti", "Herkes makul sürede yargılanma hakkına sahiptir.")]),
    ]
    mev = mz.MevzuatArsivi(mz.maddeler_tablosu(pd.DataFrame({"text": metinler, "url": ["u1", "u2", "u3", "u4"]})))
    iscilik = [f"İşçinin iş sözleşmesi işveren tarafından feshedilmiş, kıdem tazminatı ve ihbar tazminatı talep edilmiştir. İşçi {i} yıl çalışmıştır. "
               "Mahkeme kıdem tazminatının kabulüne karar vermiştir." for i in range(30)]
    df = pd.DataFrame({
        "id": [str(i) for i in range(60)], "court": ["9. Hukuk Dairesi"] * 30 + ["12. Ceza Dairesi"] * 30,
        "esas_no": [f"2019/{100 + i}" for i in range(60)], "karar_no": [f"2020/{500 + i}" for i in range(60)],
        "karar_tarihi": ["2020-01-01"] * 60, "year": [2020] * 30 + [2016] * 30, "sonuc": ["ONAMA"] * 20 + ["BOZMA"] * 10 + ["BOZMA"] * 30,
        "karma": [False] * 60, "atif": ["TBK 438"] * 30 + ["TCK 53"] * 30, "suc": [""] * 60, "alt_hukum": [""] * 60,
        "ret_metni": iscilik + [f"sanık tehdit suçu mahkumiyet ceza {i}" for i in range(30)], "son_metin": ["Hüküm onanmıştır."] * 60})
    enc = lx.stub_encoder(64)
    ars = ag.Arastirmaci(df, lx.Arama(ag.belge_tokenlari(df), enc(list(df["ret_metni"])), enc), min_n=10)
    return ars, mev


def _aym_fixture():
    import pandas as pd
    aym_df = pd.DataFrame({
        "id": ["a1", "a2", "a3"],
        "esas_no": ["2019/1010", "2020/2020", "2021/3030"],
        "court": ["Birinci Bölüm", "İkinci Bölüm", "Genel Kurul"],
        "karar_tarihi": ["2022-05-01", "2022-06-01", "2022-07-01"],
        "year": [2022, 2022, 2022],
        "sonuc": ["IHLAL", "IHLAL", "IHLAL_YOK"],
        "haklar": ["Anayasa m. 36", "makul sürede yargılanma hakkı", ""],
        "konu": ["Başvuru makul sürede yargılanma hakkının ihlal edildiği iddiasına ilişkindir."] * 3,
        "olay": ["Dava dokuz yıl sürmüştür, yargılama uzamıştır."] * 3,
        "hak_turu": ["makul_sure"] * 3,
        "hukum_ozet": ["Makul sürede yargılanma hakkının İHLAL EDİLDİĞİNE karar verildi."] * 2 + ["İHLAL EDİLMEDİĞİNE karar verildi."],
    })
    return aym_df, lx.BM25(am.aym_belge_tokenlari(aym_df))


class _Sahte:
    """Komut dizisine göre yanıt veren sahte LLM (gerçek API çağrılmaz)."""
    def __init__(self, **mod):
        self.mod = {"analiz": "is", "ilgili": True, "dogrula": True, "ozet": "temiz", "rapor": "iyi"}
        self.mod.update(mod)
        self.plan_istemleri, self.rapor_cagri, self.json_cagri = [], 0, 0

    def json_fn(self, istem, sistem="", gerekli=()):
        self.json_cagri += 1
        no = lambda e: [int(x) for x in re.findall(rf"\[{e}(\d+)\]", istem)]
        if "olay analiz asistanısın" in sistem:
            if self.mod["analiz"] == "diger":
                return {"alan": "diger", "ozet": "Hırsızlık", "olgular": [], "talep": ""}, "sahte"
            if self.mod["analiz"] == "anayasa":
                return {"alan": "anayasa", "ozet": "Yargılama 9 yıl sürdü", "olgular": ["dava uzadı"], "tarihler": [],
                        "talep": "makul sürede yargılanma hakkı ihlali", "eksik_bilgiler": []}, "sahte"
            sor = [{"soru": "Çıkış tarihi?", "neden": "x"}] if self.mod["analiz"] == "soru" else []
            return {"alan": "is", "ozet": "İşçi 3 yıl çalıştıktan sonra çıkarıldı", "olgular": ["ihbar yapılmadı"], "tarihler": [],
                    "talep": "kıdem tazminatı", "eksik_bilgiler": sor}, "sahte"
        if "araştırma planlayıcısısın" in sistem:
            self.plan_istemleri.append(istem)
            if "ALAN: Anayasa" in istem:
                return {"alt_sorular": [{"soru": "Makul sürede yargılanma hakkı ihlal edilmiş midir?",
                                         "mevzuat_sorgulari": ["makul sürede yargılanma"],
                                         "emsal_sorgulari": ["makul sürede yargılanma hakkı dokuz yıl"],
                                         "kanun_filtre": [2709]}]}, "sahte"
            return {"alt_sorular": [{"soru": "Kıdem tazminatı doğar mı?", "mevzuat_sorgulari": ["kıdem tazminatı"],
                                     "emsal_sorgulari": ["işçi kıdem tazminatı ihbar tazminatı fesih işveren"], "kanun_filtre": [1475, 4857]}]}, "sahte"
        if "GÖREV=MADDE" in sistem:
            return {"maddeler": [{"no": n, "ilgili": True, "not": "olayla ilgili"} for n in no("M")]}, "sahte"
        if "GÖREV=OZET" in sistem:
            metin = {"temiz": "İşçinin iş sözleşmesi feshedilmiş ve kıdem tazminatı kabul edilmiştir.",
                     "uydurma_no": "Karar E. 2099/77 sayılı karara atıf yapar.",
                     "kotu_alinti": "Mahkeme “bu ifade kararda hiç geçmiyor ama tırnak içinde” demiştir."}[self.mod["ozet"]]
            return {"ozetler": [{"no": n, "ozet": metin, "neden_benzer": "Aynı uyuşmazlık.", "ilgili": self.mod["ilgili"]} for n in no("E")]}, "sahte"
        if "GÖREV=DOGRULA" in sistem:
            return {"sonuclar": [{"no": n, "destekleniyor": self.mod["dogrula"], "neden": "metinde yok"} for n in no("E")]}, "sahte"
        raise AssertionError("beklenmeyen istem: " + sistem[:40])

    def metin_fn(self, istem, sistem=""):
        self.rapor_cagri += 1
        m_kunye = re.search(r"KÜNYE: ((?:Yargıtay|AYM) [^\n(]+?)\s*(?:\(|$)", istem, re.M)
        kunye = m_kunye.group(1).strip() if m_kunye else "Emsal"
        iyi = f"## Olgular\nOlay incelenmiştir.\n## Emsal kararlar\n{kunye} kararında benzer bir uyuşmazlık incelenmiştir.\n## Olası senaryolar\nTalep değerlendirilebilir."
        m = self.mod["rapor"]
        if m == "yuzde_ilk" and self.rapor_cagri == 1 or m == "hep_yuzde":
            return "Kazanma olasılığı %80 olabilir. " + iyi, "sahte"
        if m == "uydurma_no":
            return iyi + " Ayrıca E. 2099/77 sayılı karar da bu yöndedir.", "sahte"
        return iyi, "sahte"


def selftest(verbose=True):
    ars, mev = _fixture()
    aym_df, aym_bm25 = _aym_fixture()

    def t(ad, k, bilgi=""):
        assert k, f"BAŞARISIZ: {ad} {bilgi}"
        if verbose:
            print("OK  ", ad)

    def yok(*a, **k):
        raise llm_saglayici.LLMYok("test")
    olay = "İşçi olarak 3 yıl çalıştım, ihbar yapılmadan çıkarıldım, kıdem tazminatı istiyorum."

    f = _Sahte(); s = Akis(ars, mev, json_fn=f.json_fn, metin_fn=f.metin_fn).calistir(olay)
    t("tam akış: durum tamam", s["durum"] == "tamam" and s["rapor_kaynak"] == "llm:sahte", s.get("mesaj"))
    t("tam akış: kıdem için 1475 m.14 bulundu", any(m["kanun_no"] == 1475 and m["madde_no"] == "14" for m in s["mevzuat"]))
    t("tam akış: yalnızca hukuk/iş kararları (ceza yok)", len(s["emsal"]) >= 2 and all("Hukuk" in e["kunye"] for e in s["emsal"]))
    t("tam akış: kaynaklar kodla yazılır ve uyarı eklenir", "Doğrulanmış kaynaklar" in s["rapor_md"] and ag.kunye(ars.df, s["emsal"][0]["idx"]) in s["rapor_md"] and UYARI in s["rapor_md"])
    t("tam akış: ajan izi 1-6", all(any(x.startswith(f"Ajan {n}") for x in s["iz"]) for n in (1, 2, 3, 4, 5, 6)))

    f = _Sahte(analiz="anayasa"); s_aym = Akis(ars, mev, json_fn=f.json_fn, metin_fn=f.metin_fn, aym_df=aym_df, aym_bm25=aym_bm25).calistir(
        "Davam 9 yıldır sürüyor, makul sürede yargılanma hakkım ihlal edildi, AYM bireysel başvuru yapmak istiyorum.")
    t("anayasa akışı: AYM kararları bulunur", s_aym["durum"] == "tamam" and len(s_aym["emsal"]) >= 2 and all(e["kaynak_turu"] == "aym" for e in s_aym["emsal"]))

    f = _Sahte(analiz="diger"); s = Akis(ars, mev, json_fn=f.json_fn, metin_fn=f.metin_fn).calistir("Hırsızlıktan yargılanıyorum")
    t("kapsam dışı: durur, başka ajan çağrılmaz", s["durum"] == "kapsam_disi" and f.json_cagri == 1)
    f = _Sahte(analiz="soru"); a = Akis(ars, mev, json_fn=f.json_fn, metin_fn=f.metin_fn)
    s = a.calistir(olay)
    t("eksik bilgi: soru sorar", s["durum"] == "soru_gerekli" and s["sorular"][0]["soru"] == "Çıkış tarihi?")
    t("soru turu dolunca devam eder", a.calistir(olay, cevaplar=[("Çıkış tarihi?", "1 Mart")], tur=2)["durum"] == "tamam")

    f = _Sahte(ilgili=False); s = Akis(ars, mev, json_fn=f.json_fn, metin_fn=f.metin_fn).calistir(olay)
    t("geri dönüş: 3 denemeden sonra abstain", s["durum"] == "yetersiz" and s["deneme"] == 3 and len(f.plan_istemleri) == 3 and "Yeterli emsal bulunamadı" in s["mesaj"])
    t("geri dönüş: planlayıcıya geri bildirim gider", "ÖNCEKİ DENEME BAŞARISIZ" in f.plan_istemleri[1] and "ÖNCEKİ DENEME BAŞARISIZ" not in f.plan_istemleri[0])

    s = Akis(ars, mev, json_fn=yok, metin_fn=yok).calistir(olay)
    t("LLM yok: yedek akış tamamlanır", s["durum"] == "tamam" and s["rapor_kaynak"] == "kural" and "ilgililiği dil modeli ile doğrulanamadı" in s["rapor_md"]
      and any(m["kanun_no"] == 1475 for m in s["mevzuat"]), s.get("mesaj"))

    for mod, beklenen in (("uydurma_no", "esas/karar"), ("kotu_alinti", "tırnak")):
        f = _Sahte(ozet=mod); s = Akis(ars, mev, json_fn=f.json_fn, metin_fn=f.metin_fn).calistir(olay)
        t(f"denetim ({mod}): LLM özeti reddedilip alıntıya dönülür", s["durum"] == "tamam" and all(e["ozet_turu"] == "alinti" and beklenen in e["not"] for e in s["emsal"]))
    f = _Sahte(dogrula=False); s = Akis(ars, mev, json_fn=f.json_fn, metin_fn=f.metin_fn).calistir(olay)
    t("iddia-metin sınaması başarısızsa alıntıya dönülür", all(e["ozet_turu"] == "alinti" and "desteklenmedi" in e["not"] for e in s["emsal"]))

    f = _Sahte(rapor="yuzde_ilk"); s = Akis(ars, mev, json_fn=f.json_fn, metin_fn=f.metin_fn).calistir(olay)
    t("rapor: yüzde varsa yeniden istenir", s["rapor_kaynak"] == "llm:sahte" and f.rapor_cagri == 2 and "%" not in s["rapor_md"])
    for mod in ("hep_yuzde", "uydurma_no"):
        f = _Sahte(rapor=mod); s = Akis(ars, mev, json_fn=f.json_fn, metin_fn=f.metin_fn).calistir(olay)
        t(f"rapor ({mod}): denetimi geçemezse şablona düşer", s["rapor_kaynak"] == "kural" and "2099/77" not in s["rapor_md"] and "%80" not in s["rapor_md"])
    if verbose:
        print("emsal_akis: selftest GEÇTİ")
    return True


if __name__ == "__main__":
    selftest()
