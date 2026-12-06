# EmsalAI — AI Teknik Eki

## 1. Problem ve Amaç
EmsalAI; vatandaşların ve hukukçuların günlük dille anlattığı hukuki olayları Türkiye Cumhuriyeti Anayasası, temel kanunlar, Yargıtay emsal kararları ve Anayasa Mahkemesi (AYM) bireysel başvuru kararları çerçevesinde inceleyerek **doğrulanmış ve halüsinasyonsuz** ön değerlendirme raporu üreten bir karar destek sistemidir.

## 2. Veri Setleri ve Kapsam
| Veri Kaynağı | Lisans / Sürüm | Kullanılan Ölçek | Amaç |
|---|---|---|---|
| `mrfg/turkish-court-decisions` | CC0 (`e9062174ad`) | `20.000` Yargıtay kararı (`10.268` Hukuk Dairesi; aktif kapsam `2.841`), `17.067` AYM bireysel başvuru kararı (`5.314` kapsam içi) | Emsal karar ve sonuç dağılımı |
| `hasankursun/turkish-legislation-corpus` | CC-BY-4.0 (`ea8d51f820`) | `899` kanun, `33.169` ayrıştırılmış madde | Kanun maddesi getirme ve doğrulama |

Aktif kapsam şu an **İş Hukuku** (`4857`, `1475`, `7036`), **Borçlar Hukuku** (`6098` TBK), **Hukuk Muhakemeleri** (`6100` HMK) ve **Anayasa / AYM** (`2709`) ile sınırlıdır (`kapsam.py`).

## 3. Yapay Zekâ ve Hibrit RAG Mimarisi
1. **Erişim (Retrieval) Katmanı:**
   - Sözcüksel arama (`BM25`) ile `intfloat/multilingual-e5-small` tabanlı anlamsal vektör araması **Reciprocal Rank Fusion (RRF)** yöntemiyle birleştirilir (`lexagent_core.py`, `veri_yukle.py`).
2. **6 Ajanlı Karar Destek Akışı (`emsal_ajanlari.py`, `emsal_akis.py`):**
   - **Ajan 1 (Olay Analiz):** Doğal dil anlatımını yapılandırır; hukuk alanını belirler ve eksik kritik bilgi varsa en fazla 2 tur ek soru sorar.
   - **Ajan 2 (Sorgu Planlayıcı):** Olayı mevzuat ve emsal aramasına uygun alt sorulara böler (`1475 m. 14` kıdem tazminatı kuralı gibi alan korumaları içerir).
   - **Ajan 3 (Mevzuat):** Aday maddeleri getirir, yerel tablodan doğrular ve olayla ilgililiği puanlar.
   - **Ajan 4 (Emsal / AYM):** Yargıtay ve AYM kararlarından adayları çekip maskeli metin üzerinden özetler.
   - **Ajan 5 (Doğrulayıcı):** Her özet ve raporda esas/karar numarasını, kanun maddesini, tırnak içi birebir alıntıyı ve iddia-metin desteğini denetler; yetersiz kaynakta Ajan 2'ye geri döner (en fazla 3 deneme).
   - **Ajan 6 (Rapor Yazar):** Yalnızca doğrulanmış kaynaklardan olası senaryolar raporu üretir.
3. **Mini Hukuk Asistanı (`dava_rehberi.py`):**
   - Kullanıcının kısa sorularını doğrulanmış mevzuat, Yargıtay ve AYM kayıtlarına dayalı bağlamla yanıtlar.
4. **Çoklu / Ücretsiz LLM Yönlendirmesi (`llm_saglayici.py`):**
   - **Groq** (`openai/gpt-oss-20b` + `429` kota durumunda `qwen/qwen3.8-27b` ve `openai/gpt-oss-120b` döndürme), **Google Gemini** (`gemini-2.5-flash`), internetsiz yerel **Ollama** (`qwen2.5:3b`), **Grok**, **OpenAI** ve **Anthropic** desteklenir. Anahtar olmadığında veya hata durumunda kural tabanlı yedek moda düşer.

## 4. Halüsinasyon Önleme ve Güvenlik Kuralları
- **Atıf Doğrulama:** Rapordaki tüm kanun maddeleri yerel tablodan, tüm esas/karar numaraları getirilen kararlardan doğrulanır.
- **Tahmin Yasağı:** "Kazanma olasılığı %X" gibi ifadeler ve kesin hüküm dili (`_YUZDE`, `_KESIN`) reddedilir; benzer karar sayısı `n < 20` ise sonuç oranı gösterilmez.
- **KVKK Kısmi Maskeleme:** Karar metinlerindeki kişi adları (`[İSİM]`), 11 haneli numaralar (`[TCKN]`) ve IBAN'lar (`[IBAN]`) LLM çağrısı öncesinde maskelenir (`lexagent_agents.py`).

## 5. Doğrulama Testleri ve Ölçüm Metrikleri
- **Otomatik Öz Testler:** 10 modülün tamamı (`lexagent_core`, `lexagent_mevzuat`, `lexagent_agents`, `lexagent_aym`, `kapsam`, `llm_saglayici`, `emsal_ajanlari`, `emsal_akis`, `dava_rehberi`, `emsal_app`) sahte LLM ve test verisiyle ağsız `selftest()` doğrulamasından geçmektedir.
- **Mevzuat Anlamsal Arama Ölçümü (`gelistirme/olcumler/anlamsal_olcum_v1_sonuc.txt`):** 35 hukuk sorusunda `intfloat/multilingual-e5-small` ile `hit@10` başarısı eski 20 soruda `18/20` (`%90`, BM25 `16/20`), yeni 15 soruda `15/15` (`%100`, BM25 `13/15`) olarak ölçülmüştür.
- **AYM Sonuç Dağılımı Ölçümü (`gelistirme/olcumler/aym_olcum_v1_sonuc.txt`):** `17.067` AYM kararı üzerinde `3.000`'er örneklemli sıkı (aynı gün+bölüm hariç) bir-dışarıda testinde BM25 komşu dağılımı esas kararlarda `AUC 0.772–0.777` (Brier `0.0912–0.0960`, hak türü tabanı `0.560–0.580`), başvuru düzeyinde `AUC 0.782` (Brier `0.1855`) vermiştir.
