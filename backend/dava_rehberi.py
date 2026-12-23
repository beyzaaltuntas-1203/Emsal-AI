"""dava_rehberi.py - EmsalAI Dava Örnekleri Rehberi ve RAG destekli Mini Hukuk Asistanı.

Hem hukukçuların hem de hukuki süreçlere aşina olmayan vatandaşların dava türlerini örneklerle
anlamasını ve doğrulanmış mevzuat/emsal kaynaklarına dayalı hızlı sorular sormasını sağlar.
"""
import re

import numpy as np

import kapsam
import lexagent_agents as ag
import lexagent_aym as am
import lexagent_core as lx
import lexagent_mevzuat as mz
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
            "10.03.2022 tarihinde belirsiz süreli iş sözleşmesiyle bir tekstil atölyesinde çalışmaya başladım. "
            "15.11.2026 tarihinde işveren hiçbir geçerli sebep göstermeden, savunmamı almadan ve ihbar süresi tanımadan "
            "sözleşmemi feshetti. 4 yılı aşkın çalışmam nedeniyle kıdem ve ihbar tazminatımı talep etmek istiyorum."
        ),
    },
    {
        "baslik": "Fazla Mesai ve Yıllık İzin Alacağı",
        "alan": "İş Hukuku",
        "dayanak": "4857 s. İş Kanunu m. 32, 41, 46, 53, 59",
        "ozet": (
            "Haftalık 45 saati aşan çalışmalar fazla çalışma (fazla mesai) sayılır ve saatlik ücretin %50 zamlısı olarak ödenir. "
            "Kullanılmayan yıllık izin ücretleri de sözleşme sona erdiğinde işçilik alacağı olarak talep edilebilir."
        ),
        "kritik_bilgiler": [
            "Çalışma tarih aralığı ve haftalık/günlük fiili çalışma saatleri",
            "Ücret bordrolarında fazla mesai tahakkuku ve yıllık izin defteri kayıtları",
            "Zamanaşımı süresi (ücret alacaklarında 5 yıl)",
        ],
        "ornek_metin": (
            "01.02.2021 - 01.10.2026 tarihleri arasında belirsiz süreli sözleşmeyle çalıştığım lojistik firmasında "
            "haftada 6 gün günde 11 saat çalışmama rağmen fazla mesai ücretlerim ve kullanamadığım yıllık izin "
            "ücretlerim ödenmedi. İşten çıkarıldıktan sonra bu işçilik alacaklarımı talep etmek istiyorum."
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
            "Yaklaşık 80 kişinin çalıştığı fabrikada 05.05.2024 tarihinden beri belirsiz süreli iş sözleşmesiyle çalışıyordum. "
            "20.11.2026 tarihinde yazılı fesih bildirimiyle, geçerli bir sebep gösterilmeden ve savunmam alınmadan işten "
            "çıkarıldım. İşe iade ve boşta geçen süre ücretimin ödenmesini talep etmek istiyorum."
        ),
    },
    {
        "baslik": "İş Kazası Nedeniyle Maddi ve Manevi Tazminat",
        "alan": "İş Hukuku",
        "dayanak": "6098 s. TBK m. 49, 54, 56; 5510 s. Kanun m. 13; 4857 s. İş Kanunu",
        "ozet": (
            "İşverenin iş sağlığı ve güvenliği önlemlerini yeterince almaması sonucu işçinin işyerinde yaralanması veya "
            "meslek hastalığına yakalanması durumunda iş gücü kaybı ve tedavi giderleri için maddi ve manevi tazminat "
            "talep edilebilir."
        ),
        "kritik_bilgiler": [
            "İş kazasının tarihi, SGK bildirimi ve kusur oranına ilişkin inceleme tutanağı",
            "Sağlık kurulu raporu ve maluliyet (iş göremezlik) oranı",
            "Çalışma süresi ve son ücret bilgisi",
        ],
        "ornek_metin": (
            "2023 yılından beri belirsiz süreli sözleşmeyle çalıştığım inşaat şantiyesinde 12.08.2026 tarihinde "
            "işverenin gerekli iş güvenliği önlemlerini almaması ve koruyucu ekipman sağlamaması nedeniyle iş kazası "
            "geçirip yaralandım. Oluşan iş gücü kaybım için maddi ve manevi tazminat talep etmek istiyorum."
        ),
    },
    {
        "baslik": "Trafik Kazası Kaynaklı Maddi ve Manevi Tazminat",
        "alan": "Borçlar Hukuku",
        "dayanak": "6098 s. TBK m. 49, 51, 54, 56; 2918 s. KTK",
        "ozet": (
            "Karşı sürücünün kusuruyla meydana gelen trafik kazasında araç hasarı, değer kaybı, tedavi giderleri ve "
            "bedensel zararlar için kusurlu sürücüye, araç sahibine ve zorunlu trafik sigortası şirketine karşı maddi "
            "ve manevi tazminat talep edilebilir."
        ),
        "kritik_bilgiler": [
            "Kaza tespit tutanağı ve kusur dağılımı",
            "Ekspertiz / hasar faturaları veya yaralanma varsa sağlık kurulu raporu",
            "Zorunlu mali sorumluluk sigortası poliçe bilgileri",
        ],
        "ornek_metin": (
            "14.09.2026 tarihinde karayolunda meydana gelen trafik kazasında karşı taraf sürücüsünün tam kusurlu olarak "
            "aracıma çarpması sonucu aracımda ağır hasar oluştu ve yaralanarak hastanede tedavi gördüm. Kaza tutanağım "
            "mevcuttur; sürücü ve sigorta şirketinden maddi ve manevi tazminat talep etmek istiyorum."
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
            "01.10.2022 başlangıç tarihli konut kira sözleşmemin yenilenme döneminde ev sahibi TÜFE on iki aylık "
            "ortalama oranının çok üzerinde artış yaparak kirayı iki katına çıkarmak istiyor; kabul etmezsem "
            "tahliye etmemi talep etti. TBK m. 344 kapsamında haklarım nelerdir?"
        ),
    },
    {
        "baslik": "Makul Sürede Yargılanma Hakkı İhlali (AYM Bireysel Başvuru)",
        "alan": "Anayasa / AYM",
        "dayanak": "Anayasa m. 36, 141, 148; 6216 s. Kanun",
        "ozet": (
            "Hukuk, ceza veya idare davalarının makul bir süreyi aşacak şekilde yıllarca sürmesi Anayasa m. 36'daki "
            "adil yargılanma hakkı kapsamında makul sürede yargılanma hakkının ihlali sayılabilir."
        ),
        "kritik_bilgiler": [
            "Davanın açılış tarihi ve geçirdiği aşamalar (ilk derece, istinaf, temyiz)",
            "Gecikmenin başvurucudan kaynaklanmadığına dair süreç özeti",
            "Güncel başvuru yolu: Tazminat Komisyonu / iç hukuk yolları durumu",
        ],
        "ornek_metin": (
            "10.05.2016 tarihinde açtığım işçilik alacağı davası ilk derece, istinaf ve Yargıtay aşamaları arasında "
            "dokuz yılı aşkın süredir kesinleşmedi ve benden kaynaklı bir gecikme yoktur. Anayasa'nın 36. maddesi "
            "kapsamında makul sürede yargılanma hakkımın ihlali nedeniyle AYM bireysel başvurusunda bulunabilir miyim?"
        ),
    },
    {
        "baslik": "İfade Özgürlüğü İhlali (AYM Bireysel Başvuru)",
        "alan": "Anayasa / AYM",
        "dayanak": "Anayasa m. 26, 28, 148",
        "ozet": (
            "Bir kamu gücü işlemi veya mahkeme kararıyla kişinin ifade/basın özgürlüğünün ölçüsüz biçimde "
            "sınırlandığı iddiaları, olağan kanun yolları tüketildikten sonra 30 gün içinde AYM bireysel başvurusuna "
            "konu edilebilir."
        ),
        "kritik_bilgiler": [
            "Kesinleşmiş mahkeme kararının tebliğ tarihi (30 günlük süre)",
            "Müdahalenin kanuni dayanağı ve ölçülülük tartışması",
            "İstinaf / temyiz yollarının tüketilmiş olması",
        ],
        "ornek_metin": (
            "Kamuya açık bir eleştiri yazım nedeniyle hakkımda verilen manevi tazminat kararı istinaf ve temyiz "
            "incelemesinden geçerek 25.11.2026 tarihinde tarafıma tebliğ edilerek kesinleşti. İç hukuk yolları "
            "tükendiğinden ifade özgürlüğümün ihlali iddiasıyla AYM'ye bireysel başvuru yapabilir miyim?"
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


_KISA_KODLAR = sorted((k for k in mz.KISALTMA if k not in ("AY", "ESKİ_İK")), key=len, reverse=True)
_SATIR_ATIF_RE = re.compile(
    r"(?<![A-ZÇĞİÖŞÜ0-9_])(" + "|".join(map(re.escape, _KISA_KODLAR)) + r")"
    r"(?:['’][A-ZÇĞİÖŞÜ]{1,4})?\s+(?:(EK|GEÇİCİ)\s+)?(?:M\.|MD\.|MADDE\.?)?\s*(\d{1,4}(?:/[A-ZÇĞİÖŞÜ])?)(?!\d)"
)
_KANUN_ATIF_RE = re.compile(
    r"(?<!\d)(\d{3,4})\s+(?:SAYILI\s+[^.;?!]{0,60}?(?:KANUN|YASA)[A-ZÇĞİÖŞÜ'’]*\s+)?"
    r"(?:(EK|GEÇİCİ)\s+)?(?:(?:M\.|MD\.|MADDE\.?)\s*(\d{1,4}(?:/[A-ZÇĞİÖŞÜ])?)|(\d{1,4}(?:/[A-ZÇĞİÖŞÜ])?)\s*(?:\.|['’]?[A-ZÇĞİÖŞÜ]{0,4})?\s*MADDE)"
)
_SORU_DOLGU = {
    "NEDİR", "NE", "DİYOR", "DEMEK", "DEMEKTİR", "HAKKINDA", "KONUSUNDA", "İLGİLİ",
    "MADDE", "MADDESİ", "MADDELERİ", "MADDELER", "KANUN", "KANUNU", "KANUNUN",
    "HÜKÜM", "HÜKMÜ", "METİN", "METNİ", "AÇIKLA", "AÇIKLAR", "MISIN", "MİSİN",
    "MUSUN", "MÜSÜN", "NELERDİR", "HANGİLERİDİR", "NASIL", "VE", "İLE", "VEYA",
    "YA", "DA", "DE", "Mİ", "MI", "MU", "MÜ", "BU", "ŞU", "BİR", "İÇİN", "GÖRE",
    "S", "M", "MD",
}
_KAVRAM_GENISLETME = (
    (re.compile(r"\bihbar\b"), "süreli fesih bildirim süresi iki hafta dört hafta altı hafta sekiz hafta"),
    (re.compile(r"\bkıdem\b"), "1475 kıdem tazminatı bir yıl"),
    (re.compile(r"fazla\s+mesai"), "fazla çalışma haftalık kırkbeş saat"),
    (re.compile(r"yıllık\s+izin"), "yıllık ücretli izin"),
    (re.compile(r"işe\s+iade"), "feshin geçersizliği geçerli sebep otuz işçi altı ay"),
    (re.compile(r"bireysel\s+başvuru"), "6216 bireysel başvuru usulü otuz gün"),
)


class MiniAsistan:
    """Doğrulanmış mevzuat ve emsal/AYM indeksine dayalı hızlı soru-cevap asistanı."""

    def __init__(self, ars, mev, aym_df=None, aym_bm25=None, metin_fn=None):
        self.ars = ars
        self.mev = mev
        self.aym_df = aym_df.reset_index(drop=True) if aym_df is not None else None
        self.aym_bm25 = aym_bm25
        self.metin_fn = metin_fn or llm_saglayici.uret
        self._kapsam_idx = None
        if ars is not None and "court" in ars.df.columns:
            etiket = kapsam.yargitay_etiketle(ars.df)
            self._kapsam_idx = {i for i, e in enumerate(etiket) if e}

    def _dogrudan_maddeleri_getir(self, soru):
        """Soru içinde geçen kanun+madde atıflarını (ör. 'TBK 344 nedir?') doğrudan tablodan getirir."""
        if self.mev is None:
            return [], [], []
        hedefler = []
        dm = ag._dogrudan_madde(soru)
        if dm:
            hedefler.append(dm)

        ust = lx.tr_upper(soru)
        araliklar = []
        for m in _SATIR_ATIF_RE.finditer(ust):
            tur = {"EK": "ek", "GEÇİCİ": "gecici"}.get(m.group(2) or "", "madde")
            hedefler.append((m.group(1), tur, m.group(3)))
            araliklar.append(m.span())
        for m in _KANUN_ATIF_RE.finditer(ust):
            tur = {"EK": "ek", "GEÇİCİ": "gecici"}.get(m.group(2) or "", "madde")
            madde = m.group(3) or m.group(4)
            if madde:
                hedefler.append((m.group(1), tur, madde))
                araliklar.append(m.span())
        for _, no, madde in mz.metinden_atiflar(soru):
            hedefler.append((str(no), "madde", str(madde)))

        mev_sonuc, gorulen, bulunan_kanunlar = [], set(), set()
        for kanun, tur, madde in hedefler:
            g = self.mev.getir(kanun, madde, tur)
            if not g["bulundu"] or g.get("islenmis"):
                continue
            anahtar = (int(g["kanun_no"]), g["tur"], g["madde_no"])
            if anahtar in gorulen:
                continue
            gorulen.add(anahtar)
            bulunan_kanunlar.add(int(g["kanun_no"]))
            mev_sonuc.append({
                "kisa": g["kisa"],
                "baslik": g.get("baslik", ""),
                "metin": _s(g["metin"], 600),
                "_anahtar": anahtar,
            })

        # Atıf dışında kalan anlamlı arama sözcükleri (yalnızca "TBK 344 nedir?" ise boş kalır)
        temiz = ust
        for bas, son in sorted(araliklar, reverse=True):
            temiz = temiz[:bas] + " " + temiz[son:]
        kalan = [w for w in re.findall(r"[A-ZÇĞİÖŞÜ0-9]+", temiz) if w not in _SORU_DOLGU and not w.isdigit()]
        return mev_sonuc, bulunan_kanunlar, kalan

    @staticmethod
    def _sorgu_genislet(sorgu):
        kucuk = kapsam.tr_kucuk(sorgu)
        ek = [e for r, e in _KAVRAM_GENISLETME if r.search(kucuk)]
        return f"{sorgu} {' '.join(ek)}" if ek else sorgu

    def _kaynak_topla(self, soru):
        mev_sonuc = []
        dogrudan, bulunan_kanunlar, kalan = [], set(), []
        if self.mev is not None:
            dogrudan, bulunan_kanunlar, kalan = self._dogrudan_maddeleri_getir(soru)
            gorulen = set()
            for m in dogrudan:
                gorulen.add(m.pop("_anahtar"))
                mev_sonuc.append(m)

            # Doğrudan madde bulunduysa ve soruda başka konu kelimesi yoksa alakasız BM25 sonuçları ekleme
            if not mev_sonuc or kalan:
                ham_sorgu = " ".join(kalan) if (mev_sonuc and kalan) else soru
                arama_sorgu = self._sorgu_genislet(ham_sorgu)
                kanun_filtre = sorted(bulunan_kanunlar) if (mev_sonuc and len(bulunan_kanunlar) == 1) else None
                if not kanun_filtre:
                    alanlar = kapsam.metin_alanlari(soru)
                    if alanlar:
                        kanun_filtre = kapsam.kanunlar(alanlar)
                r = ag.mevzuat_ajani(self.mev, arama_sorgu, k=4, kanunlar=kanun_filtre)
                if not r.get("idx") and kanun_filtre:
                    r = ag.mevzuat_ajani(self.mev, arama_sorgu, k=4, kanunlar=None)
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

        karar_sorgu = (f"{mev_sonuc[0]['kisa']} {mev_sonuc[0]['baslik']}" if (dogrudan and not kalan and mev_sonuc) else soru)
        yar_sonuc = []
        if self.ars is not None:
            for i, _ in self.ars.arama.ara(karar_sorgu, k=30, havuz=200):
                if self._kapsam_idx is not None and i not in self._kapsam_idx:
                    continue
                row = self.ars.df.iloc[i]
                yar_sonuc.append({
                    "kunye": ag.kunye(self.ars.df, i),
                    "sonuc": ag.SONUC_ADI.get(row["sonuc"], row["sonuc"]),
                    "alinti": ag.kisisel_veri_maskele(_s(ag.alinti_temizle(row["ret_metni"]), 320)),
                })
                if len(yar_sonuc) >= 3:
                    break

        aym_sonuc = []
        if self.aym_df is not None and self.aym_bm25 is not None:
            skor = self.aym_bm25.skor(lx.tokenize(karar_sorgu))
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
            ozet_parca.append("_Not: Doğal dille açıklama için `.env` dosyasına (veya `EMSAL_AYAR_ACIK=1` ile açılan Ayarlar sekmesine) ücretsiz bir API anahtarı (Gemini / Groq) ya da yerel Ollama ekleyebilirsiniz._")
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

    r3 = asistan_kural.yanitla("TBK 438 nedir?")
    t("doğrudan madde sorusu doğru maddeyi getirir", "TBK m. 438" in r3["yanit"] and "4857" not in r3["kaynaklar"] and "Anayasa" not in r3["kaynaklar"])

    r4 = asistan_kural.yanitla("tbk m. 438 ne diyor?")
    t("küçük harfli doğrudan madde sorusu da çalışır", "TBK m. 438" in r4["yanit"] and "Deneme hizmet sözleşmesi" in r4["yanit"])

    r5 = asistan_kural.yanitla("TBK 438 deneme sözleşmesi hakkında ne diyor?")
    t("madde + ek konu sorusunda ilgili madde ilk sırada gelir", r5["kaynaklar"].splitlines()[1].startswith("- Mevzuat: **TBK m. 438**"))

    r6 = asistan_kural.yanitla("İhbar süresi çalışma yılına göre kaç haftadır?")
    t("ihbar sorusu İK m. 17'yi bulur ve ceza kararı getirmez", "İK m. 17" in r6["kaynaklar"] and "Ceza" not in r6["kaynaklar"])

    if verbose:
        print("dava_rehberi: selftest GEÇTİ")
    return True


if __name__ == "__main__":
    selftest()
