"""emsal_app.py - EmsalAI arayüzü: olayı yazın, ajan akışı çalışsın, doğrulanmış raporu görün.

Çalıştırma (EmsalAI-main klasöründe):
    .\\.venv\\Scripts\\python.exe emsal_app.py
veya Windows'ta doğrudan:
    calistir_windows.bat

İlk açılışta veri ve arama indeksi yüklenir.
Dil modeli anahtarı yoksa sistem yedek modda çalışır (kural tabanlı analiz, alıntı özetleri, şablon rapor).
API anahtarlarını `.env` dosyasından veya doğrudan arayüzdeki "API Anahtarı & Model Ayarları" sekmesinden girebilirsiniz.

Arayüz mantığı (Oturum) Gradio'dan bağımsızdır ve ayrıca test edilir; Gradio yalnızca arayuz_kur() içinde kullanılır.
"""
import os
import traceback

import dava_rehberi as dr
import emsal_ajanlari as ea
import emsal_akis as ak
import kapsam
import llm_saglayici

ORNEK_KARTLAR = [
    ("💼 Kıdem & İhbar (İş)", dr.DAVA_ORNEKLERI[0]["ornek_metin"]),
    ("⏱️ Fazla Mesai (İş)", dr.DAVA_ORNEKLERI[1]["ornek_metin"]),
    ("🏭 İşe İade (İş)", dr.DAVA_ORNEKLERI[2]["ornek_metin"]),
    ("🏠 Kira Artışı (TBK)", dr.DAVA_ORNEKLERI[3]["ornek_metin"]),
    ("🔑 Kiracı Tahliye (TBK)", dr.DAVA_ORNEKLERI[4]["ornek_metin"]),
    ("🛡️ Haksız Fiil (TBK)", dr.DAVA_ORNEKLERI[5]["ornek_metin"]),
    ("⚖️ Makul Süre (AYM)", dr.DAVA_ORNEKLERI[6]["ornek_metin"]),
    ("🗣️ İfade Özgürlüğü (AYM)", dr.DAVA_ORNEKLERI[7]["ornek_metin"]),
]
ORNEKLER = [m for _, m in ORNEK_KARTLAR]
EN_KISA = 25

EMSAL_CSS = """
.gradio-container {
    max-width: 1220px !important;
    margin: 0 auto !important;
    padding-bottom: 84px !important;
}
.emsal-hero {
    background: linear-gradient(135deg, #0d2238 0%, #173a5e 60%, #23507d 100%);
    border-radius: 16px;
    padding: 18px 24px;
    color: #f8fafc;
    border-bottom: 4px solid #d4a24c;
    box-shadow: 0 12px 28px rgba(13, 34, 56, 0.18);
    margin-bottom: 10px;
}
.emsal-hero-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 16px;
}
.emsal-brand {
    display: flex;
    align-items: center;
    gap: 14px;
}
.emsal-logo-box {
    width: 52px;
    height: 52px;
    border-radius: 14px;
    background: rgba(212, 162, 76, 0.14);
    border: 1.5px solid rgba(212, 162, 76, 0.75);
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}
.emsal-hero h1 {
    margin: 0;
    font-size: 1.7rem;
    font-weight: 700;
    letter-spacing: -0.02em;
    color: #ffffff;
}
.emsal-tagline {
    margin: 2px 0 0 0;
    color: #cbd5e1;
    font-size: 0.9rem;
}
.emsal-badges {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
}
.emsal-badge {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    background: rgba(255, 255, 255, 0.10);
    border: 1px solid rgba(212, 162, 76, 0.55);
    color: #fef3c7;
    padding: 6px 12px;
    border-radius: 999px;
    font-size: 0.80rem;
    font-weight: 600;
}
.emsal-ornek-chip button {
    border: 1px solid #cbd5e1 !important;
    background: #f8fafc !important;
    color: #0f2942 !important;
    font-weight: 500 !important;
    border-radius: 10px !important;
}
.emsal-ornek-chip button:hover {
    border-color: #d4a24c !important;
    background: #fffbeb !important;
}
.emsal-status-bar {
    background: #f8fafc;
    border: 1px solid #cbd5e1;
    border-left: 4px solid #1d4ed8;
    border-radius: 10px;
    padding: 10px 14px;
    margin-bottom: 10px;
}
.emsal-panel {
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 14px;
    padding: 16px;
    box-shadow: 0 4px 16px rgba(15, 23, 42, 0.05);
}
.emsal-rapor {
    background: #fcfdff;
    border: 1px solid #cbd5e1;
    border-top: 3px solid #0d2238;
    border-radius: 12px;
    padding: 18px 22px;
}
#emsal-bot-fab {
    position: fixed !important;
    bottom: 20px !important;
    right: 24px !important;
    z-index: 9999 !important;
    width: auto !important;
    min-width: 185px !important;
    border-radius: 999px !important;
    background: linear-gradient(135deg, #0d2238, #1e4b7a) !important;
    color: #ffffff !important;
    border: 2px solid #d4a24c !important;
    box-shadow: 0 10px 26px rgba(13, 34, 56, 0.35) !important;
    font-weight: 600 !important;
    padding: 10px 18px !important;
}
#emsal-bot-pencere {
    position: fixed !important;
    bottom: 76px !important;
    right: 24px !important;
    z-index: 9998 !important;
    width: 390px !important;
    max-width: calc(100vw - 32px) !important;
    background: #ffffff !important;
    border: 1px solid #cbd5e1 !important;
    border-top: 4px solid #d4a24c !important;
    border-radius: 16px !important;
    padding: 12px !important;
    box-shadow: 0 20px 48px rgba(13, 34, 56, 0.30) !important;
}
#emsal-bot-kapat {
    min-width: 36px !important;
    max-width: 42px !important;
    padding: 4px 8px !important;
}
"""


def llm_durumu():
    return llm_saglayici.durum_ozeti()


class Oturum:
    """Bir kullanıcı adımını (ilk analiz ya da soruya cevap) çalıştırıp ekranda gösterilecek metinleri üretir."""

    def __init__(self, akis):
        self.akis = akis

    def adim(self, olay, cevap="", bekleyen=None):
        """Döner: dict(durum, soru, rapor, iz, bekleyen). bekleyen: önceki adımda soru sorulduysa onun bilgisi."""
        bos = {"durum": "", "soru": "", "rapor": "", "iz": "", "bekleyen": None}
        if bekleyen and (cevap or "").strip():
            olay_metni = bekleyen["olay"]
            cevaplar = bekleyen["cevaplar"] + [(" / ".join(q["soru"] for q in bekleyen["sorular"]), cevap.strip())]
            tur = bekleyen["tur"] + 1
        else:
            olay_metni, cevaplar, tur = (olay or "").strip(), [], 0
            if len(olay_metni) < EN_KISA:
                return dict(bos, durum="Lütfen olayı biraz daha ayrıntılı anlatın (kim, ne zaman, ne oldu, ne talep ediyorsunuz).")
        try:
            s = self.akis.calistir(olay_metni, cevaplar, tur)
        except Exception as e:
            return dict(bos, durum=f"Beklenmeyen bir hata oluştu ({type(e).__name__}). Ayrıntı ajan izinde.",
                        iz="```\n" + traceback.format_exc()[-1500:] + "\n```")
        iz = "\n".join(f"- {x}" for x in s.get("iz", []))
        if s["durum"] == "soru_gerekli":
            sorular = "\n".join(f"{i}. **{q['soru']}**" + (f" _({q['neden']})_" if q.get("neden") else "") for i, q in enumerate(s["sorular"], 1))
            yeni = {"olay": olay_metni, "cevaplar": cevaplar, "tur": tur, "sorular": s["sorular"]}
            return {"durum": "Daha doğru bir analiz için birkaç bilgiye ihtiyaç var. Aşağıdaki soruları cevaplayıp \"Cevapla ve devam et\" düğmesine basın.",
                    "soru": sorular, "rapor": "", "iz": iz, "bekleyen": yeni}
        if s["durum"] == "tamam":
            uyari = ""
            if s["rapor_kaynak"] == "kural" and s.get("llm_hata") and llm_saglayici.hazir_saglayicilar():
                uyari = f" ⚠ Dil modeli yanıt vermedi (`{s['llm_hata']}`), şablon rapora düşüldü — **API Anahtarı & Ayarlar** sekmesinden bağlantıyı test edebilirsiniz."
            return {"durum": f"Rapor hazır. Kaynaklar doğrulandı (deneme sayısı: {s['deneme']}). Rapor kaynağı: {s['rapor_kaynak']}.{uyari}",
                    "soru": "", "rapor": s["rapor_md"], "iz": iz, "bekleyen": None}
        return {"durum": s["mesaj"], "soru": "", "rapor": "", "iz": iz, "bekleyen": None}


def _gecmisten_ciftler(gecmis):
    ciftler = []
    son_u = None
    for m in gecmis or []:
        if not isinstance(m, dict):
            continue
        rol, icerik = m.get("role"), m.get("content", "")
        if isinstance(icerik, list):
            icerik = " ".join(p.get("text", "") for p in icerik if isinstance(p, dict))
        if rol == "user":
            son_u = str(icerik)
        elif rol == "assistant" and son_u is not None:
            ciftler.append((son_u, str(icerik)))
            son_u = None
    return ciftler


def _hero_html():
    return """
    <div class="emsal-hero">
      <div class="emsal-hero-top">
        <div class="emsal-brand">
          <div class="emsal-logo-box" aria-label="EmsalAI Logo">
            <svg width="32" height="32" viewBox="0 0 32 32" fill="none" xmlns="http://www.w3.org/2000/svg">
              <path d="M16 3L27 7.5V15.5C27 22.3 22.3 27.6 16 29.5C9.7 27.6 5 22.3 5 15.5V7.5L16 3Z" stroke="#d4a24c" stroke-width="2" fill="rgba(212,162,76,0.12)"/>
              <path d="M16 8V22M10.5 11.5H21.5M10.5 11.5L8.2 16.5H12.8L10.5 11.5ZM21.5 11.5L19.2 16.5H23.8L21.5 11.5ZM13 22H19" stroke="#fef3c7" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/>
            </svg>
          </div>
          <div>
            <h1>EmsalAI</h1>
            <p class="emsal-tagline">Hukuki Karar Destek &amp; Emsal Araştırma Platformu</p>
          </div>
        </div>
        <div class="emsal-badges">
          <span class="emsal-badge">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#d4a24c" stroke-width="2.2"><path d="M3 21h18M5 21V7l7-4 7 4v14M9 21v-6h6v6"/></svg>
            Yargıtay &amp; AYM
          </span>
          <span class="emsal-badge">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#d4a24c" stroke-width="2.2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6M8 13h8M8 17h6"/></svg>
            Mevzuat RAG
          </span>
          <span class="emsal-badge">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#d4a24c" stroke-width="2.2"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="M9 12l2 2 4-4"/></svg>
            Kaynak Doğrulama
          </span>
          <span class="emsal-badge">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#d4a24c" stroke-width="2.2"><rect x="3" y="11" width="18" height="10" rx="2"/><circle cx="12" cy="5" r="2"/><path d="M12 7v4M8 16h.01M16 16h.01"/></svg>
            Mini AI Asistan
          </span>
        </div>
      </div>
    </div>
    """


def arayuz_kur(oturum, ozet, asistan=None, paylas=False):
    import gradio as gr
    if asistan is None:
        akis = oturum.akis
        asistan = dr.MiniAsistan(akis.ars, akis.mev, getattr(akis, "aym_df", None), getattr(akis, "aym_bm25", None))
    ayarlar_kilitli = bool(paylas) and os.environ.get("EMSAL_AYAR_ACIK", "0") != "1"

    v = llm_saglayici.VARSAYILAN_MODELLER
    mevcut_secim = (os.environ.get("LLM_SAGLAYICI") or "otomatik").strip().lower()
    if mevcut_secim not in ("otomatik", "gemini", "groq", "ollama", "grok", "openai", "anthropic", "yok"):
        mevcut_secim = "otomatik"
    ornek_basliklar = [o["baslik"] for o in dr.DAVA_ORNEKLERI]

    with gr.Blocks(title="EmsalAI — Hukuki Karar Destek & Mini Asistan") as app:
        gr.HTML(_hero_html())
        with gr.Column(elem_classes=["emsal-status-bar"]):
            gr.Markdown(ozet)
            llm_bilgi = gr.Markdown(llm_durumu())

        with gr.Tabs() as sekmeler:
            # ---------------------- SEKME 1: Olay Analizi ----------------------
            with gr.Tab("⚖️ Olay Analizi & Karar Destek", id="analiz"):
                with gr.Row():
                    with gr.Column(scale=5, elem_classes=["emsal-panel"]):
                        olay = gr.Textbox(
                            label="Hukuki olayınızı anlatın",
                            lines=7,
                            placeholder="Örn: Üç yıldır çalıştığım işyerinden önceden haber verilmeden çıkarıldım; kıdem ve ihbar tazminatımı talep etmek istiyorum...",
                        )
                        with gr.Row():
                            analiz = gr.Button("🔍 Analiz Et ve Rapor Üret", variant="primary")
                            temizle = gr.Button("🧹 Temizle")
                        gr.Markdown("**Örnek Olaylar (tıklayınca kutuyu otomatik doldurur):**")
                        ornek_btnler = []
                        with gr.Row():
                            for etiket, _ in ORNEK_KARTLAR[:4]:
                                ornek_btnler.append(gr.Button(etiket, size="sm", elem_classes=["emsal-ornek-chip"]))
                        with gr.Row():
                            for etiket, _ in ORNEK_KARTLAR[4:]:
                                ornek_btnler.append(gr.Button(etiket, size="sm", elem_classes=["emsal-ornek-chip"]))
                    with gr.Column(scale=3, elem_classes=["emsal-panel"]):
                        gr.Markdown(
                            "### 📋 4 Adımda Karar Destek\n"
                            "1. **Olay Analizi:** Olgular, talepler ve hukuk alanı çıkarılır.\n"
                            "2. **RAG Arama:** İlgili kanun maddeleri + Yargıtay / AYM kararları bulunur.\n"
                            "3. **Doğrulama:** Her esas/karar numarası ve kanun maddesi tablodan denetlenir.\n"
                            "4. **Rapor:** Olası hukuki senaryolar kaynaklarıyla sunulur."
                        )
                        with gr.Column(visible=False) as soru_kutusu:
                            soru = gr.Markdown(label="Eksik Bilgi Soruları")
                            cevap = gr.Textbox(label="Ek sorulara cevabınız", lines=3, placeholder="Sorulan ek bilgileri buraya yazın...")
                            devam = gr.Button("💬 Cevapla ve Devam Et", variant="primary")

                durum = gr.Markdown()
                rapor = gr.Markdown(elem_classes=["emsal-rapor"])
                with gr.Accordion("🔎 Ajan izi (sistemin adımları ve hata teşhisi)", open=False):
                    iz = gr.Markdown()
                bekleyen = gr.State(None)

                def _cikti(r):
                    return r["durum"], r["soru"], r["rapor"], r["iz"], r["bekleyen"], "", gr.Column(visible=bool(r["bekleyen"]))

                def ilk(o):
                    return _cikti(oturum.adim(o, "", None))

                def sonraki(o, c, b):
                    return _cikti(oturum.adim(o, c, b))

                def sifirla():
                    return "", "", "", "", "", None, "", gr.Column(visible=False)

                cikislar = [durum, soru, rapor, iz, bekleyen, cevap, soru_kutusu]
                analiz.click(ilk, [olay], cikislar)
                devam.click(sonraki, [olay, cevap, bekleyen], cikislar)
                temizle.click(sifirla, None, [olay, durum, soru, rapor, iz, bekleyen, cevap, soru_kutusu])
                for b, (_, metin) in zip(ornek_btnler, ORNEK_KARTLAR):
                    b.click(lambda m=metin: m, None, [olay])

            # ---------------------- SEKME 2: Mini Hukuk Asistanı ----------------------
            with gr.Tab("🤖 Mini Hukuk Asistanı", id="asistan"):
                with gr.Column(elem_classes=["emsal-panel"]):
                    gr.Markdown(
                        "Mevzuat maddeleri (`TBK 344`, `İK 17` vb.), dava süreçleri veya haklarınız hakkında kısa sorular sorun. "
                        "Asistan yanıtını **yalnızca veri tabanındaki doğrulanmış kanun ve emsal kararlara** dayandırır."
                    )
                    sohbet = gr.Chatbot(label="EmsalAI Mini Asistan", height=420)
                    with gr.Row():
                        asistan_soru = gr.Textbox(
                            label="Sorunuz",
                            placeholder="Örn: Kıdem tazminatı alma şartları nelerdir? veya TBK 344 ne diyor?",
                            scale=5,
                        )
                        asistan_gonder = gr.Button("Sor", variant="primary", scale=1)
                        asistan_temizle = gr.Button("Temizle", scale=1)
                    with gr.Row():
                        hizli_btnler = [gr.Button(s, size="sm") for s in dr.ASISTAN_ORNEK_SORULAR]

                def _sor_cevapla(mesaj, gecmis):
                    gecmis = list(gecmis or [])
                    if not (mesaj or "").strip():
                        return gecmis, ""
                    sonuc = asistan.yanitla(mesaj, _gecmisten_ciftler(gecmis))
                    gecmis.append({"role": "user", "content": mesaj.strip()})
                    gecmis.append({"role": "assistant", "content": sonuc["yanit"]})
                    return gecmis, ""

                asistan_gonder.click(_sor_cevapla, [asistan_soru, sohbet], [sohbet, asistan_soru])
                asistan_soru.submit(_sor_cevapla, [asistan_soru, sohbet], [sohbet, asistan_soru])
                asistan_temizle.click(lambda: ([], ""), None, [sohbet, asistan_soru])
                for b, hazir_s in zip(hizli_btnler, dr.ASISTAN_ORNEK_SORULAR):
                    b.click(lambda g, q=hazir_s: _sor_cevapla(q, g), [sohbet], [sohbet, asistan_soru])

            # ---------------------- SEKME 3: Dava Örnekleri & Rehber ----------------------
            with gr.Tab("📚 Dava Örnekleri & Rehber", id="rehber"):
                with gr.Column(elem_classes=["emsal-panel"]):
                    gr.Markdown(
                        "Hangi durumda hangi dava yoluna veya kanun maddelerine bakıldığını **gerçekçi senaryo örnekleriyle** inceleyin. "
                        "Seçtiğiniz örneği tek tıkla **Olay Analizi** sekmesine aktarabilirsiniz."
                    )
                    with gr.Row():
                        rehber_sec = gr.Dropdown(
                            choices=ornek_basliklar,
                            value=ornek_basliklar[0],
                            label="İncelemek istediğiniz dava örneğini seçin",
                            scale=4,
                        )
                        aktar_btn = gr.Button("🚀 Bu Örneği Olay Analizine Aktar", variant="primary", scale=2)
                    rehber_detay = gr.Markdown(dr.ornek_detay_md(ornek_basliklar[0]))
                    gr.Dataframe(
                        value=dr.rehber_tablosu(),
                        headers=["No", "Dava / Uyuşmazlık Türü", "Alan", "Temel Kanun Maddeleri", "Kısa Açıklama"],
                        label="Tüm Örnek Senaryolar",
                        wrap=True,
                        interactive=False,
                    )

                def _ornek_degisti(baslik):
                    return dr.ornek_detay_md(baslik)

                def _analize_aktar(baslik):
                    metin = next((o["ornek_metin"] for o in dr.DAVA_ORNEKLERI if o["baslik"] == baslik), ORNEKLER[0])
                    return metin, gr.Tabs(selected="analiz")

                rehber_sec.change(_ornek_degisti, [rehber_sec], [rehber_detay])
                aktar_btn.click(_analize_aktar, [rehber_sec], [olay, sekmeler])

            # ---------------------- SEKME 4: API Anahtarı & Ayarlar ----------------------
            with gr.Tab("⚙️ API Anahtarı & Ayarlar", id="ayarlar"):
                with gr.Column(elem_classes=["emsal-panel"]):
                    if ayarlar_kilitli:
                        gr.Markdown(
                            "### 🔒 Geçici Paylaşım Modu\n"
                            "Uygulama şu an herkese açık geçici link (`share=True`) ile paylaşıldığı için "
                            "API anahtarı ve `.env` ayarları güvenlik amacıyla kilitlenmiştir. Mevcut aktif dil modeli çalışmaya devam eder."
                        )
                    else:
                        gr.Markdown(
                            "### Ücretsiz ve Ücretli LLM Sağlayıcıları\n"
                            "- **Groq (Ücretsiz Katman — Önerilen):** `https://console.groq.com/keys` adresinden `gsk_...` anahtarı alın (varsayılan model: `openai/gpt-oss-20b`).\n"
                            "- **Google Gemini (Ücretsiz Katman):** `https://aistudio.google.com/api-keys` adresinden anahtar alın (yeni anahtarlar `AQ...` veya `AIza...` olabilir; "
                            "`403` alırsanız Google Cloud'da **Generative Language API**'yi etkinleştirin).\n"
                            "- **Ollama (%100 Ücretsiz, Yerel):** İnternet ve API anahtarı olmadan bilgisayarınızda çalışır (`OLLAMA_MODEL=qwen2.5:3b`).\n"
                            "- Ayarları girdikten sonra **Bağlantıyı Test Et** düğmesiyle anahtarınızın çalışıp çalışmadığını doğrulayın."
                        )
                        with gr.Row():
                            saglayici = gr.Dropdown(
                                choices=["otomatik", "gemini", "groq", "ollama", "grok", "openai", "anthropic", "yok"],
                                value=mevcut_secim,
                                label="LLM Sağlayıcı ('otomatik' sırayla hazır olanı dener)",
                            )
                            env_kaydet = gr.Checkbox(label=".env dosyasına kaydet (kalıcı)", value=True)
                        with gr.Row():
                            groq_key = gr.Textbox(label="Groq API Key (gsk_... — ücretsiz katmanı var)", type="password", placeholder="gsk_...")
                            groq_model = gr.Textbox(label="Groq Model", value=os.environ.get("GROQ_MODEL", ""), placeholder=v["groq"])
                        with gr.Row():
                            gemini_key = gr.Textbox(label="Gemini API Key (AQ... / AIza... — ücretsiz katmanı var)", type="password", placeholder="AQ... / AIza...")
                            gemini_model = gr.Textbox(label="Gemini Model", value=os.environ.get("GEMINI_MODEL", ""), placeholder=v["gemini"])
                        with gr.Row():
                            ollama_model = gr.Textbox(label="Ollama Yerel Model (%100 ücretsiz, anahtar gerekmez)", value=os.environ.get("OLLAMA_MODEL", ""), placeholder=v["ollama"])
                            ollama_host = gr.Textbox(label="Ollama Adresi (OLLAMA_HOST)", value=os.environ.get("OLLAMA_HOST", ""), placeholder="http://127.0.0.1:11434")
                        with gr.Row():
                            grok_key = gr.Textbox(label="Grok / xAI API Key (XAI_API_KEY)", type="password", placeholder="xai-...")
                            grok_model = gr.Textbox(label="Grok Model", value=os.environ.get("GROK_MODEL", ""), placeholder=v["grok"])
                        with gr.Row():
                            openai_key = gr.Textbox(label="OpenAI API Key (OPENAI_API_KEY)", type="password", placeholder="sk-...")
                            openai_model = gr.Textbox(label="OpenAI Model", value=os.environ.get("OPENAI_MODEL", ""), placeholder=v["openai"])
                        with gr.Row():
                            anthropic_key = gr.Textbox(label="Anthropic API Key (ANTHROPIC_API_KEY)", type="password", placeholder="sk-ant-...")
                            anthropic_model = gr.Textbox(label="Anthropic Model", value=os.environ.get("ANTHROPIC_MODEL", ""), placeholder=v["anthropic"])
                        with gr.Row():
                            ayar_btn = gr.Button("💾 API Ayarlarını Kaydet ve Uygula", variant="primary")
                            test_btn = gr.Button("🩺 Bağlantıyı Test Et (Canlı Kontrol)")
                        ayar_sonuc = gr.Markdown()

                        def _uygula(sec, gk, gm, gqk, gqm, om_, oh, xk, xm, ok_, om, ak_, am_, kay):
                            yeni_durum = llm_saglayici.ayar_uygula(
                                saglayici=sec,
                                gemini_key=gk, gemini_model=gm,
                                groq_key=gqk, groq_model=gqm,
                                ollama_model=om_, ollama_host=oh,
                                grok_key=xk, grok_model=xm,
                                openai_key=ok_, openai_model=om,
                                anthropic_key=ak_, anthropic_model=am_,
                                kaydet=bool(kay),
                            )
                            not_txt = "Ayarlar uygulandı" + (" ve `.env` dosyasına kaydedildi." if kay else " (yalnızca bu oturum için).")
                            return yeni_durum, not_txt

                        def _test_et():
                            return llm_saglayici.baglanti_testi()

                        ayar_btn.click(
                            _uygula,
                            [saglayici, gemini_key, gemini_model, groq_key, groq_model, ollama_model, ollama_host,
                             grok_key, grok_model, openai_key, openai_model, anthropic_key, anthropic_model, env_kaydet],
                            [llm_bilgi, ayar_sonuc],
                        )
                        test_btn.click(_test_et, None, [ayar_sonuc])

        # ---------------------- KÖŞEDE MİNİK YÜZEN AI BOTU ----------------------
        bot_acik = gr.State(False)
        bot_fab = gr.Button("⚖️ Mini Hukuk Botu", elem_id="emsal-bot-fab")
        with gr.Column(visible=False, elem_id="emsal-bot-pencere") as bot_pencere:
            with gr.Row():
                gr.Markdown("**🤖 EmsalAI Mini Asistan**")
                bot_kapat = gr.Button("✕", size="sm", elem_id="emsal-bot-kapat")
            kose_sohbet = gr.Chatbot(
                value=[{"role": "assistant", "content": "Merhaba! Kanun maddeleri (ör. `TBK 344`), haklarınız veya dava süreçleri hakkında kısa bir soru sorabilirsiniz."}],
                show_label=False,
                height=250,
            )
            with gr.Row():
                kose_chip1 = gr.Button("Kıdem şartı?", size="sm")
                kose_chip2 = gr.Button("TBK 344 nedir?", size="sm")
            with gr.Row():
                kose_girdi = gr.Textbox(placeholder="Kısa soru yazın...", show_label=False, scale=4)
                kose_gonder = gr.Button("Gönder", variant="primary", scale=1)

            def _bot_ac_kapat(acik):
                yeni = not bool(acik)
                return yeni, gr.Column(visible=yeni)

            def _bot_kapat():
                return False, gr.Column(visible=False)

            bot_fab.click(_bot_ac_kapat, [bot_acik], [bot_acik, bot_pencere])
            bot_kapat.click(_bot_kapat, None, [bot_acik, bot_pencere])
            kose_gonder.click(_sor_cevapla, [kose_girdi, kose_sohbet], [kose_sohbet, kose_girdi])
            kose_girdi.submit(_sor_cevapla, [kose_girdi, kose_sohbet], [kose_sohbet, kose_girdi])
            kose_chip1.click(lambda g: _sor_cevapla("Kıdem tazminatı alabilmek için hangi şartlar gerekir?", g), [kose_sohbet], [kose_sohbet, kose_girdi])
            kose_chip2.click(lambda g: _sor_cevapla("TBK 344 kira artışı konusunda ne diyor?", g), [kose_sohbet], [kose_sohbet, kose_girdi])

    return app


def main():
    import gradio as gr
    import veri_yukle
    v = veri_yukle.yukle()
    if v["mev"] is None:
        raise SystemExit("Mevzuat tablosu yüklenemedi (veri/mevzuat klasörünü kontrol edin).")
    akis = ak.Akis(v["ars"], v["mev"], aym_df=v["aym_df"], aym_bm25=v["aym_bm25"])
    asistan = dr.MiniAsistan(v["ars"], v["mev"], v["aym_df"], v["aym_bm25"])
    alanlar = ", ".join(ea.ALAN_ADI[a] for a in sorted(kapsam.AKTIF_ALANLAR))
    aym_bilgi = f", {len(v['aym_df']):,} AYM kararı" if v["aym_df"] is not None else ""
    ozet = (f"**Kapsam:** {alanlar}. **Veri:** {len(akis.kapsam_idx):,} Yargıtay kararı (kapsama giren){aym_bilgi}, {len(v['mev'].df):,} mevzuat maddesi. "
            f"**Arama:** {v['model_adi']}" + (" + anlamsal mevzuat" if v["mev_anlamsal"] else ", mevzuat yalnızca sözcük eşleşmesiyle"))
    paylas = os.environ.get("EMSAL_PAYLAS", "0") == "1"
    sifre = (os.environ.get("EMSAL_SIFRE") or "").strip()
    auth = (os.environ.get("EMSAL_KULLANICI", "emsal"), sifre) if sifre else None
    app = arayuz_kur(Oturum(akis), ozet, asistan=asistan, paylas=paylas)
    tema = gr.themes.Soft(primary_hue="blue", secondary_hue="amber")
    port = int(os.environ.get("EMSAL_PORT", 7861))
    print(f"Tarayıcıda açılıyor: http://127.0.0.1:{port}  (paylaşım={'AÇIK' if paylas else 'kapalı'}, durdurmak için Ctrl+C)")
    try:
        app.launch(share=paylas, auth=auth, inbrowser=True, server_name="127.0.0.1", server_port=port, theme=tema, css=EMSAL_CSS)
    except OSError:
        print(f"⚠ Port {port} kullanılamıyor; boş bir port seçiliyor...")
        app.launch(share=paylas, auth=auth, inbrowser=True, server_name="127.0.0.1", server_port=None, theme=tema, css=EMSAL_CSS)


def selftest(verbose=True):
    ars, mev = ak._fixture()
    aym_df, aym_bm25 = ak._aym_fixture()

    def t(ad, k, bilgi=""):
        assert k, f"BAŞARISIZ: {ad} {bilgi}"
        if verbose:
            print("OK  ", ad)
    olay = "İşçi olarak 3 yıl çalıştım, ihbar yapılmadan çıkarıldım, kıdem tazminatı istiyorum."

    f = ak._Sahte(); o = Oturum(ak.Akis(ars, mev, json_fn=f.json_fn, metin_fn=f.metin_fn, aym_df=aym_df, aym_bm25=aym_bm25))
    r = o.adim(olay)
    t("tam adım: rapor ve iz dolu", "Rapor hazır" in r["durum"] and "Doğrulanmış kaynaklar" in r["rapor"] and r["iz"].startswith("- Ajan 1") and r["bekleyen"] is None)
    t("çok kısa girdi uyarılır", "ayrıntılı" in o.adim("kısa")["durum"])

    f = ak._Sahte(analiz="soru"); o = Oturum(ak.Akis(ars, mev, json_fn=f.json_fn, metin_fn=f.metin_fn))
    r = o.adim(olay)
    t("soru adımı: soru gösterilir, bekleyen saklanır", "Çıkış tarihi?" in r["soru"] and r["bekleyen"]["tur"] == 0 and r["rapor"] == "")
    r2 = o.adim(olay, "1 Mart", r["bekleyen"])
    t("cevap sonrası akış sürer (tur sınırı dolana dek soru gelebilir)", r2["bekleyen"] is None or r2["bekleyen"]["tur"] == 1)
    r3 = o.adim(olay, "1 Mart", {"olay": olay, "cevaplar": [("a", "b")], "tur": 1, "sorular": [{"soru": "Çıkış tarihi?"}]})
    t("tur sınırında rapor üretilir", "Rapor hazır" in r3["durum"])

    f = ak._Sahte(analiz="diger"); o = Oturum(ak.Akis(ars, mev, json_fn=f.json_fn, metin_fn=f.metin_fn))
    t("kapsam dışı mesajı", "kapsamı dışında" in o.adim("Hırsızlık suçundan yargılanıyorum, ne olur?")["durum"])
    f = ak._Sahte(ilgili=False); o = Oturum(ak.Akis(ars, mev, json_fn=f.json_fn, metin_fn=f.metin_fn))
    r = o.adim(olay)
    t("yetersiz emsal: rapor yok, ileti var", "Yeterli emsal bulunamadı" in r["durum"] and r["rapor"] == "" and "geri dönülüyor" in r["iz"])

    class Bozuk:
        def calistir(self, *a, **k):
            raise ValueError("test")
    r = Oturum(Bozuk()).adim(olay)
    t("beklenmeyen hata çökertmez", "Beklenmeyen" in r["durum"] and "ValueError" in r["iz"])

    t("sohbet geçmişi dönüşümü", _gecmisten_ciftler([{"role": "user", "content": "Soru"}, {"role": "assistant", "content": "Yanıt"}]) == [("Soru", "Yanıt")])

    eski_env = dict(os.environ)
    try:
        for k in ("GEMINI_API_KEY", "GROQ_API_KEY", "OLLAMA_MODEL", "OLLAMA_HOST",
                  "XAI_API_KEY", "GROK_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "LLM_SAGLAYICI"):
            os.environ.pop(k, None)
        t("llm durumu: anahtarsız yedek mod", "yedek mod" in llm_durumu())
    finally:
        os.environ.clear(); os.environ.update(eski_env)
    if verbose:
        print("emsal_app: selftest GEÇTİ")
    return True


if __name__ == "__main__":
    import sys
    if "--test" in sys.argv:
        selftest()
    else:
        main()
