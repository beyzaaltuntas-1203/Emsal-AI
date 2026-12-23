# EmsalAI

Türk hukuku için **6 ajanlı RAG (Retrieval-Augmented Generation)** tabanlı **karar destek ve emsal araştırma** platformu.  
Hukuki danışmanlık değildir; her çıktı bir avukat tarafından doğrulanmalıdır.

**Proje Ekibi:** Beyza Altuntaş · Arda Damar  
**Teknik Mimari ve Ölçümler:** [docs/AI_TEKNIK_EKI.md](docs/AI_TEKNIK_EKI.md)

## Özellikler

| Modül / Arayüz | Ne Yapar? |
|---|---|
| **Olay Analizi & Karar Destek** (`frontend/emsal_app.py`) | Doğal dille anlatılan olayı analiz eder, kritik bilgi eksikse en fazla 2 tur ek soru sorar, ilgili kanun maddeleri ile Yargıtay / AYM kararlarını getirir, her atfı kaynak metinden denetleyip karar destek raporu üretir. |
| **Mini Hukuk Asistanı** (`frontend/emsal_app.py` + yüzen bot) | `TBK 344`, `İK 17` gibi mevzuat maddeleri ve haklar hakkında doğrulanmış kaynaklara dayalı hızlı soru-cevap sunar. |
| **Çok Sekmeli Klasik Demo** (`frontend/demo.py`) | Emsal karar arama, AYM bireysel başvuru arama, mevzuat arama, sözleşme ön tarama ve doğrulanmış atıflı dilekçe iskeleti oluşturma sekmelerini içerir. |

**Temel Doğrulama İlkeleri:**
- **Halüsinasyon denetimi:** Raporda ve özetlerde geçen esas/karar numaraları, kanun maddeleri ve tırnak içi alıntılar kaynak tablo ve metinlerden deterministik olarak doğrulanır; doğrulanamayan özetin yerine kararın kendi metninden alıntı gösterilir.
- **Tahmin yasağı:** "Kazanma olasılığı" veya yüzde tahmini verilmez; yalnızca benzer kararların dağılımı (`n >= 20` ise) ve olası hukuki senaryolar sunulur.
- **KVKK maskeleme:** Karar metinlerindeki kişi adları, 11 haneli sayılar ve IBAN bilgileri dış modele gönderilmeden önce kısmen maskelenir.

## Kurulum ve Çalıştırma

### Windows

```bat
git clone https://github.com/beyzaaltuntas-1203/Emsal-AI.git
cd Emsal-AI
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
copy .env.example .env
```

Çalıştırma (`main.py` veya `calistir_windows.bat` ile):

```bat
calistir_windows.bat          # python main.py      -> Ana karar destek arayüzü (http://127.0.0.1:7861)
calistir_windows.bat demo     # python main.py --demo -> Çok sekmeli klasik demo (http://127.0.0.1:7860)
calistir_windows.bat test     # python main.py --test -> Tüm modül öz testleri (10 modül)
calistir_windows.bat gomme    # python main.py --gomme -> Mevzuat anlamsal arama gömmeleri
```

### Linux / macOS

```bash
git clone https://github.com/beyzaaltuntas-1203/Emsal-AI.git && cd Emsal-AI
bash kurulum.sh               # .venv kurar ve öz testleri çalıştırır
bash calistir.sh app          # Ana karar destek arayüzü (veya: demo | indir)
```

### Dil Modeli Ayarları ve Ortam Değişkenleri

Örnek yapılandırma [.env.example](.env.example) dosyasındadır. `LLM_SAGLAYICI=otomatik` sırayla kullanılabilir sağlayıcıyı dener:
- **Ücretsiz / Yerel:** `GEMINI_API_KEY` (`gemini-2.5-flash`), `GROQ_API_KEY` (`openai/gpt-oss-20b`), `OLLAMA_MODEL` (yerel, anahtarsız)
- **Diğer:** `XAI_API_KEY` (`grok-3-mini`), `OPENAI_API_KEY` (`gpt-4o-mini`), `ANTHROPIC_API_KEY` (`claude-sonnet-4-20250514`)
- Hiçbir anahtar tanımlı değilse sistem **kural tabanlı yedek modda** çalışmaya devam eder.

Diğer ayarlar: `EMSAL_PORT=7861` (arayüz portu) · `EMSAL_AYAR_ACIK=1` (arayüzde API ayarları sekmesini açar) · `EMSAL_PAYLAS=1` (geçici paylaşım bağlantısı).

## Veri Seti

Karar ve mevzuat veri seti boyutu (~5,5 GB) ve KVKK gereği depoda yalnızca kod tutulur. İki yoldan kurabilirsiniz:

1. **Hızlı Kurulum (Hazır Veri Paketi — ~116 MB):** GitHub **Releases (`veri-v1`)** sayfasından `emsalai_veri_hazir_v1.tar` dosyasını indirip kurun:
   - Windows: `.venv\Scripts\python.exe main.py --veri-kur <tar_dosya_yolu>`
   - Linux/macOS: `bash veri_kur.sh <tar_dosya_yolu>`
2. **Sıfırdan Tam İndirme (~5,5 GB):** `python main.py --indir` (detaylar için bkz. [docs/VERI.md](docs/VERI.md)).

- **Kararlar:** `mrfg/turkish-court-decisions` (CC0)
- **Mevzuat:** `hasankursun/turkish-legislation-corpus` (CC-BY-4.0, mevzuat.gov.tr kaynaklı)

## Proje Yapısı

```text
Emsal-AI/
├── main.py                      # Ana giriş noktası (arayüz, demo, test, veri indirme, gömme)
├── frontend/                    # Gradio kullanıcı arayüzü katmanı
│   ├── emsal_app.py             # 6 ajanlı RAG arayüzü (Olay Analizi, Mini Asistan + yüzen bot)
│   └── demo.py                  # Klasik çok sekmeli demo arayüzü
├── backend/                     # Çekirdek RAG, ajanlar, LLM, mevzuat, AYM ve veri katmanı
│   ├── emsal_ajanlari.py        # Ajan 1 (Olay Analiz) ve Ajan 2 (Sorgu Planlayıcı)
│   ├── emsal_akis.py            # Ajan 3-6 akışı, doğrulama ve geri dönüş döngüsü
│   ├── dava_rehberi.py          # 8 örnek dava rehberi ve RAG destekli MiniAsistan
│   ├── llm_saglayici.py         # Çoklu LLM katmanı (Gemini, Groq, Ollama, Grok, OpenAI, Anthropic)
│   ├── veri_yukle.py            # Yargıtay, Mevzuat ve AYM indeks yükleyici
│   ├── kapsam.py                # Aktif hukuk alanları ve kanun/karar filtreleme kuralları
│   ├── lexagent_core.py         # Sonuç çıkarıcı, BM25, RRF birleştirme ve istatistik
│   ├── lexagent_mevzuat.py      # Kanun metinlerini maddelere bölme ve atıf doğrulama
│   ├── lexagent_aym.py          # AYM bireysel başvuru konu/olay ve hak türü çıkarımı
│   ├── lexagent_agents.py       # KVKK maskeleme, künye ve madde doğrulama yardımcıları
│   ├── indir.py                 # Veri ve mevzuat indirme betiği
│   ├── gommeler_uret_v1.py      # Anlamsal arama gömme (embedding) üreticisi
│   └── teshis.py                # Veri paketi ve kapsam tanı aracı
├── docs/                        # AI_TEKNIK_EKI.md ve VERI.md
└── gelistirme/                  # Ölçüm betikleri, test düzenekleri ve geliştirme defterleri
```
