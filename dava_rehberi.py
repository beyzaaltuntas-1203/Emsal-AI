"""dava_rehberi.py - EmsalAI Dava Örnekleri Rehberi ve RAG destekli Mini Hukuk Asistanı.

Hem hukukçuların hem de hukuki süreçlere aşina olmayan vatandaşların dava türlerini örneklerle
anlamasını ve doğrulanmış mevzuat/emsal kaynaklarına dayalı hızlı sorular sormasını sağlar.
"""
import re

import numpy as np

import lexagent_agents as ag
import lexagent_aym as am
import lexagent_core as lx
import llm_saglayici

DAVA_ORNEKLERI = [
    {
        "baslik": "Kıdem ve İhbar Tazminatı (Haksız Fesih)",
        "alan": "İş Hukuku",
        "dayanak": "1475 s. Kanun m. 14; 4857 s. İş Kanunu m. 17, 25; 7036 s. Kanun m. 3 (arabuluculuk)",
        "ozet": (
            "Aynı işverene bağlı en az 1 yıl çalışan işçinin, iş sözleşmesinin işveren tarafından haklı bir neden olmaksızın "
            "sona erdirilmesi (veya işçinin haklı nedenle feshetmesi) halinde kıdem tazminatı; bildirim sürelerine uyulmadan "
            "çıkarılması halinde ayrıca ihbar tazminatı gündeme gelir."
        ),
        "kritik_bilgiler": [
            "İşe giriş ve işten çıkış tarihleri (en az 1 yıl çalışma şartı ve ihbar süresi hesabı için)",
            "İşten çıkarılma gerekçesi ve yazılı fesih bildirimi olup olmadığı",
            "Son brüt maaş ve düzenli yan haklar (yol, yemek, ikramiye)",
            "Zorunlu arabuluculuk başvuru durumu (dava şartıdır)",
        ],
        "ornek_metin": (
            "Üç yıldır bir tekstil atölyesinde sigortalı olarak çalışıyordum. Geçen ay işveren performans düşüklüğü "
            "iddiasıyla savunmamı almadan, yazılı bildirim ve ihbar süresi tanımadan iş sözleşmemi feshetti. "
            "Kıdem ve ihbar tazminatımı talep etmek istiyorum."
        ),
    },
    {
        "baslik": "Fazla Mesai ve Ödenmemiş Ücret Alacağı",
        "alan": "İş Hukuku",
        "dayanak": "4857 s. İş Kanunu m. 32, 41, 46, 47",
        "ozet": (
            "Haftalık 45 saati aşan çalışmalar fazla çalışma (fazla mesai) sayılır ve saatlik ücretin %50 zamlısı olarak ödenir. "
            "Ulusal bayram, genel tatil ve hafta tatili çalışmalarının ödenmemesi de işçilik alacağı davasına konu olur."
        ),
        "kritik_bilgiler": [
            "Haftalık/günlük fiili çalışma saatleri (giriş-çıkış kayıtları, vardiya çizelgeleri, tanık)",
            "Ücret bordrolarında fazla mesai tahakkuku ve 'ihtirazi kayıt' olup olmadığı",
            "Zamanaşımı süresi (ücret alacaklarında 5 yıl)",
        ],
        "ornek_metin": (
            "Beş yıl çalıştığım lojistik firmasında haftada 6 gün günde 11 saat çalıştım ancak fazla mesai ücretlerim "
            "bordroda gösterilmedi ve ödenmedi. Son ay maaşım da eksik yatırıldı. İşten ayrıldıktan sonra fazla mesai "
            "ve ödenmemiş ücret alacaklarımı talep etmek istiyorum."
        ),
    },
    {
        "baslik": "İşe İade Davası (Geçersiz Fesih)",
        "alan": "İş Hukuku",
        "dayanak": "4857 s. İş Kanunu m. 18, 19, 20, 21",
        "ozet": (
            "30 veya daha fazla işçi çalıştıran işyerinde en az 6 ay kıdemi olan belirsiz süreli işçi, geçerli sebep "
            "olmadan işten çıkarılırsa feshin geçersizliği ve işe iade talep edebilir. Fesih bildiriminden itibaren "
            "1 ay içinde arabulucuya başvurmak zorunludur."
        ),
        "kritik_bilgiler": [
            "Fesih bildiriminin tebliğ tarihi (1 aylık hak düşürücü arabuluculuk süresi!)",
            "İşyerinde çalışan toplam işçi sayısı (en az 30 işçi şartı)",
            "İşçinin kıdemi (en az 6 ay) ve sözleşme türü (belirsiz süreli)",
        ],
        "ornek_metin": (
            "Yaklaşık 80 kişinin çalıştığı bir çağrı merkezinde iki yıldır belirsiz süreli sözleşmeyle çalışıyordum. "
            "On gün önce yazılı fesih bildirimiyle gerekçe belirtilmeden işten çıkarıldım. İşe iade ve boşta geçen "
            "süre tazminatı için nasıl bir yol izlemeliyim?"
        ),
    },
    {
        "baslik": "Kira Bedelinin Tespiti ve Kira Artışı",
        "alan": "Borçlar Hukuku",
        "dayanak": "6098 s. Türk Borçlar Kanunu (TBK) m. 344, 345",
        "ozet": (
            "Yenilenen kira dönemlerinde kira artışı kanuni üst sınırla (TÜFE 12 aylık ortalama) sınırlıdır. "
            "Ancak 5 yılı dolduran kira sözleşmelerinde kiraya veren veya kiracı, rayiç bedel dikkate alınarak "
            "kira bedelinin tespitini mahkemeden isteyebilir."
        ),
        "kritik_bilgiler": [
            "Kira sözleşmesinin başlangıç tarihi (5 yıl dolup dolmadığı)",
            "Mevcut kira bedeli ve sözleşmedeki artış şartı",
            "Yeni dönemden en az 30 gün önce ihtarname veya dava açılıp açılmadığı",
        ],
        "ornek_metin": (
            "Dört yıldır oturduğum konut için kira sözleşmesinin yenilenme döneminde ev sahibi TÜFE oranının çok üzerinde "
            "bir artış yaparak kirayı iki katına çıkarmak istiyor; kabul etmezsem evden çıkmamı talep etti. "
            "Kanuni haklarım ve kira bedelinin tespiti açısından durum nedir?"
        ),
    },
    {
        "baslik": "Konut / İşyeri Tahliye İhtilafı (İhtiyaç veya Temerrüt)",
        "alan": "Borçlar Hukuku",
        "dayanak": "6098 s. TBK m. 315, 347, 350, 352",
        "ozet": (
            "Kiraya veren belirli süreli konut/işyeri sözleşmesini yalnızca süre bitti diye sonlandıramaz; ancak "
            "kendisinin/yakınlarının samimi konut ihtiyacı, yazılı tahliye taahhüdü veya kira bedelinin ödenmemesi "
            "(temerrüt / iki haklı ihtar) gibi kanuni sebeplerle tahliye davası açabilir."
        ),
        "kritik_bilgiler": [
            "Tahliye gerekçesi (ihtiyaç, tahliye taahhütnamesi, ödenmeyen kira vb.)",
            "İhtarname tarihleri ve verilen 30 günlük ödeme süresi",
            "Kira uyuşmazlıklarında zorunlu arabuluculuk şartı",
        ],
        "ornek_metin": (
            "Kiracım son üç aydır kira bedelini ödemiyor. Kendisine noterden ihtarname göndererek 30 gün süre verdim "
            "ancak süre geçmesine rağmen ödeme yapmadı. Ödenmemiş kiraların tahsili ve tahliye davası açabilir miyim?"
        ),
    },
    {
        "baslik": "Haksız Fiil Kaynaklı Maddi ve Manevi Tazminat",
        "alan": "Borçlar Hukuku",
        "dayanak": "6098 s. TBK m. 49, 50, 51, 56, 58",
        "ozet": (
            "Kusurlu ve hukuka aykırı bir fiille başkasına zarar veren kişi, bu zararı gidermekle yükümlüdür. "
            "Bedensel zararlarda tedavi gideri, kazanç kaybı ve manevi tazminat; malvarlığı zararlarında fiili "
            "zarar talep edilebilir."
        ),
        "kritik_bilgiler": [
            "Olayın tarihi ve kusur durumu (kaza tutanağı, polis/bilirkişi raporu)",
            "Zararın kapsamı (fatura, sağlık kurulu raporu, hasar tespiti)",
            "Zarar ve failin öğrenilmesinden itibaren zamanaşımı (2 yıl / her halde 10 yıl)",
        ],
        "ornek_metin": (
            "Geçen yıl komşu dairedeki tadilat sırasında tesisat patlaması nedeniyle evimin tavanı ve eşyaları ağır "
            "hasar gördü. Hasar tespit tutanağı tutulmasına rağmen karşı taraf zararı karşılamayı reddediyor. "
            "Maddi tazminat talep edebilir miyim?"
        ),
    },
    {
        "baslik": "Makul Sürede Yargılanma Hakkı İhlali (AYM Bireysel Başvuru)",
        "alan": "Anayasa / AYM",
        "dayanak": "Anayasa m. 36, 141, 148; 6216 s. Kanun",
        "ozet": (
            "Hukuk, ceza veya idare davalarının makul bir süreyi aşacak şekilde yıllarca sürmesi Anayasa m. 36'daki "
            "adil yargılanma hakkı kapsamında makul sürede yargılanma hakkının ihlali sayılabilir. "
            "İç hukuk yolları (varsa Tazminat Komisyonu) tüketildikten sonra 30 gün içinde AYM'ye başvurulabilir."
        ),
        "kritik_bilgiler": [
            "Davanın açılış tarihi ve geçirdiği aşamalar (ilk derece, istinaf, temyiz)",
            "Gecikmenin başvurucudan kaynaklanmadığına dair süreç özeti",
            "Güncel başvuru yolu: Adalet Bakanlığı Tazminat Komisyonu ön koşulu",
        ],
        "ornek_metin": (
            "2016 yılında açtığım alacak davası ilk derece, istinaf ve Yargıtay incelemeleri arasında dokuz yıldır "
            "sonuçlanmadı. Makul sürede yargılanma hakkımın ihlal edildiği gerekçesiyle Anayasa Mahkemesine bireysel "
            "başvuru yapabilir miyim?"
        ),
    },
    {
        "baslik": "İfade Özgürlüğü veya Özel Hayatın Gizliliği İhlali (AYM)",
        "alan": "Anayasa / AYM",
        "dayanak": "Anayasa m. 20, 26, 148",
        "ozet": (
            "Bir kamu gücü işlemi veya mahkeme kararıyla kişinin ifade/basın özgürlüğünün ya da özel hayatı, "
            "haberleşme gizliliği ve kişisel verilerinin ölçüsüz biçimde sınırlandığı iddiaları, olağan kanun yolları "
            "tüketildikten sonra AYM bireysel başvurusuna konu edilebilir."
        ),
        "kritik_bilgiler": [
            "İhlale yol açtığı iddia edilen kesinleşmiş mahkeme kararı ve tebliğ tarihi (30 günlük süre)",
            "Müdahalenin kanuni dayanağı ve ölçülülük tartışması",
            "Olağan kanun yollarının (istinaf/temyiz/itiraz) tüketilmiş olması",
        ],
        "ornek_metin": (
            "Sosyal medyada yaptığım bir eleştiri paylaşımı nedeniyle hakkımda verilen tazminat kararı istinaf ve temyiz "
            "aşamalarından geçerek geçen hafta kesinleşti. İfade özgürlüğümün ihlal edildiği iddiasıyla AYM'ye bireysel "
            "başvuru yapabilir miyim?"
        ),
    },
]

ASISTAN_ORNEK_SORULAR = [
    "Kıdem tazminatı alabilmek için hangi şartlar gerekir?",
    "TBK 344 kira artışı konusunda ne diyor?",
    "İhbar süresi çalışma yılına göre kaç haftadır?",
    "AYM bireysel başvuru süresi kaç gündür?",
]

SISTEM_ASISTAN = (
    "Sen EmsalAI Hukuk Mini Asistanısın. Vatandaşların ve hukukçuların hukuki sorularını sade, anlaşılır Türkçe ile "
    "yanıtlarsın. YALNIZCA aşağıda verilen doğrulanmış mevzuat maddelerine ve emsal/AYM karar özetlerine dayan; "
    "verilmeyen madde numarası, esas/karar numarası veya kural uydurma. Kazanma olasılığı ya da kesin hüküm "
    "tahmini verme; olasılık dili kullan ve sonunda bunun genel bilgilendirme/karar destek olduğunu belirt."
)


def rehber_tablosu():
    """Dava örnekleri sekmesindeki tablo satırlarını döndürür."""
    return [
        [i + 1, o["baslik"], o["alan"], o["dayanak"], o["ozet"][:140] + "…"]
        for i, o in enumerate(DAVA_ORNEKLERI)
    ]


def ornek_detay_md(secim):
    """Seçilen örnek dava başlığına veya sırasına göre ayrıntılı rehber metni döndürür."""
    hedef = None
    if isinstance(secim, int):
        if 0 <= secim < len(DAVA_ORNEKLERI):
            hedef = DAVA_ORNEKLERI[secim]
    else:
        for o in DAVA_ORNEKLERI:
            if o["baslik"] == secim:
                hedef = o
                break
    if hedef is None:
        hedef = DAVA_ORNEKLERI[0]
    maddeler = "\n".join(f"- {k}" for k in hedef["kritik_bilgiler"])
    return (
        f"### {hedef['baslik']}\n"
        f"**Alan:** {hedef['alan']} · **Temel Dayanaklar:** {hedef['dayanak']}\n\n"
        f"**Süreç Nasıl İşler?**\n{hedef['ozet']}\n\n"
        f"**Dava veya Analiz Öncesi Hazırlanması Gereken Kritik Bilgiler:**\n{maddeler}\n\n"
        f"**Örnek Olay Anlatımı (\"Olay Analizi\" sekmesine tek tıkla aktarabilirsiniz):**\n> {hedef['ornek_metin']}"
    )


def _s(x, n=500):
    return re.sub(r"\s+", " ", str(x if x is not None else "")).strip()[:n]


class MiniAsistan:
    """Doğrulanmış mevzuat ve emsal/AYM indeksine dayalı hızlı soru-cevap asistanı."""

    def __init__(self, ars, mev, aym_df=None, aym_bm25=None, metin_fn=None):
        self.ars = ars
        self.mev = mev
        self.aym_df = aym_df.reset_index(drop=True) if aym_df is not None else None
        self.aym_bm25 = aym_bm25
        self.metin_fn = metin_fn or llm_saglayici.uret

    def _kaynak_topla(self, soru):
        mev_sonuc = []
        if self.mev is not None:
            r = ag.mevzuat_ajani(self.mev, soru, k=4)
            gorulen = set()
            for i in r.get("idx", []):
                row = self.mev.df.iloc[i]
                anahtar = (int(row["kanun_no"]), row["tur"], row["madde_no"])
                if anahtar in gorulen:
                    continue
                gorulen.add(anahtar)
                g = self.mev.getir(anahtar[0], anahtar[2], anahtar[1])
                if g["bulundu"] and not g.get("islenmis"):
                    mev_sonuc.append({
                        "kisa": g["kisa"],
                        "baslik": g.get("baslik", ""),
                        "metin": _s(g["metin"], 600),
                    })

        yar_sonuc = []
        if self.ars is not None:
            for i, _ in self.ars.arama.ara(soru, k=3, havuz=200):
                row = self.ars.df.iloc[i]
                yar_sonuc.append({
                    "kunye": ag.kunye(self.ars.df, i),
                    "sonuc": ag.SONUC_ADI.get(row["sonuc"], row["sonuc"]),
                    "alinti": ag.kisisel_veri_maskele(_s(ag.alinti_temizle(row["ret_metni"]), 320)),
                })

        aym_sonuc = []
        if self.aym_df is not None and self.aym_bm25 is not None:
            skor = self.aym_bm25.skor(lx.tokenize(soru))
            for idx in np.argsort(-skor)[:2]:
                idx = int(idx)
                if skor[idx] <= 0:
                    break
                row = self.aym_df.iloc[idx]
                aym_sonuc.append({
                    "kunye": f"AYM {row.get('court', '')}, B. {row['esas_no']}".strip(),
                    "sonuc": am.SONUC_ADI.get(row["sonuc"], row["sonuc"]),
                    "alinti": ag.kisisel_veri_maskele(_s(row.get("konu") or row.get("olay"), 280)),
                })
        return mev_sonuc[:4], yar_sonuc[:3], aym_sonuc[:2]

    def yanitla(self, soru, gecmis=None):
        """Döner: dict(yanit, kaynaklar, mod, hata)."""
        q = _s(soru, 1500)
        if len(q) < 4:
            return {"yanit": "Lütfen sorunuzu biraz daha açık yazın (ör. 'Kıdem tazminatı şartları nelerdir?').",
                    "kaynaklar": "", "mod": "uyari", "hata": ""}

        mev_list, yar_list, aym_list = self._kaynak_topla(q)
        baglam_satir = []
        for j, m in enumerate(mev_list, 1):
            baglam_satir.append(f"[M{j}] {m['kisa']}" + (f" ({m['baslik']})" if m["baslik"] else "") + f": {m['metin']}")
        for j, e in enumerate(yar_list, 1):
            baglam_satir.append(f"[E{j}] {e['kunye']} (Sonuç: {e['sonuc']}): {e['alinti']}")
        for j, a in enumerate(aym_list, 1):
            baglam_satir.append(f"[A{j}] {a['kunye']} (Sonuç: {a['sonuc']}): {a['alinti']}")

        onceki = ""
        if gecmis:
            son_turlar = gecmis[-3:]
            onceki = "ÖNCEKİ SOHBET:\n" + "\n".join(
                f"Kullanıcı: {_s(u, 200)}\nAsistan: {_s(c, 300)}" for u, c in son_turlar if u and c
            ) + "\n\n"

        istem = (
            f"{onceki}SORU: {q}\n\n"
            f"DOĞRULANMIŞ KAYNAKLAR:\n" + ("\n".join(baglam_satir) if baglam_satir else "Doğrudan eşleşen kayıt bulunamadı.") +
            "\n\nBu kaynaklara dayanarak soruyu sade, maddeli ve anlaşılır biçimde yanıtla."
        )

        kaynak_md = self._kaynaklar_md(mev_list, yar_list, aym_list)
        try:
            metin, ad = self.metin_fn(istem, SISTEM_ASISTAN)
            return {
                "yanit": f"{metin.strip()}\n\n{kaynak_md}\n\n_Yanıt kaynağı: `llm:{ad}` · Bu bilgi genel değerlendirmedir, hukuki danışmanlık değildir._",
                "kaynaklar": kaynak_md,
                "mod": f"llm:{ad}",
                "hata": "",
            }
        except llm_saglayici.LLMYok as e:
            hata = _s(e, 160)
            ozet_parca = ["Dil modeli şu an aktif olmadığı için sorunuzla doğrudan eşleşen **doğrulanmış kaynaklar** aşağıda listelenmiştir:"]
            if mev_list:
                ozet_parca.append("**İlgili Mevzuat Maddeleri:**\n" + "\n".join(
                    f"- **{m['kisa']}**" + (f" ({m['baslik']})" if m["baslik"] else "") + f": {m['metin'][:320]}" for m in mev_list
                ))
            if yar_list or aym_list:
                ozet_parca.append("**Benzer Karar Özetleri:**\n" + "\n".join(
                    f"- **{k['kunye']}** ({k['sonuc']}): {k['alinti']} …" for k in (yar_list + aym_list)
                ))
            if not (mev_list or yar_list or aym_list):
                ozet_parca.append("Bu soru için doğrudan eşleşen madde veya karar bulunamadı. Farklı anahtar sözcüklerle tekrar deneyebilirsiniz.")
            ozet_parca.append("_Not: Doğal dille açıklama için Ayarlar sekmesinden çalışan bir ücretsiz API anahtarı (ör. AIza... Gemini veya gsk_... Groq) veya yerel Ollama ekleyebilirsiniz._")
            return {
                "yanit": "\n\n".join(ozet_parca),
                "kaynaklar": kaynak_md,
                "mod": "kural",
                "hata": hata,
            }

    @staticmethod
    def _kaynaklar_md(mev_list, yar_list, aym_list):
        if not (mev_list or yar_list or aym_list):
            return ""
        satir = ["**Kullanılan doğrulanmış kaynaklar:**"]
        for m in mev_list:
            satir.append(f"- Mevzuat: **{m['kisa']}**")
        for k in yar_list + aym_list:
            satir.append(f"- Karar: **{k['kunye']}** ({k['sonuc']})")
        return "\n".join(satir)


def selftest(verbose=True):
    import emsal_akis as ak
    ars, mev = ak._fixture()
    aym_df, aym_bm25 = ak._aym_fixture()

    def t(ad, kosul):
        assert kosul, f"BAŞARISIZ: {ad}"
        if verbose:
            print("OK  ", ad)

    t("rehber tablosu dolu", len(rehber_tablosu()) == len(DAVA_ORNEKLERI) and len(DAVA_ORNEKLERI) >= 6)
    t("örnek detay metni", "Kıdem ve İhbar Tazminatı" in ornek_detay_md(0) and "Örnek Olay Anlatımı" in ornek_detay_md(0))

    def yok(*a, **k):
        raise llm_saglayici.LLMYok("test yok")

    asistan_kural = MiniAsistan(ars, mev, aym_df, aym_bm25, metin_fn=yok)
    r1 = asistan_kural.yanitla("Kıdem tazminatı için kaç yıl çalışmak gerekir?")
    t("mini asistan yedek modda mevzuat bulur", r1["mod"] == "kural" and "1475" in r1["yanit"])

    asistan_llm = MiniAsistan(ars, mev, aym_df, aym_bm25, metin_fn=lambda i, s="": ("En az 1 yıl çalışılmış olması gerekir.", "sahte"))
    r2 = asistan_llm.yanitla("Kıdem tazminatı şartı nedir?")
    t("mini asistan LLM modunda kaynaklı yanıt verir", r2["mod"] == "llm:sahte" and "1 yıl" in r2["yanit"] and "Kullanılan doğrulanmış kaynaklar" in r2["yanit"])

    if verbose:
        print("dava_rehberi: selftest GEÇTİ")
    return True


if __name__ == "__main__":
    selftest()
