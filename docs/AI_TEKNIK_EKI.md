# EmsalAI — Teknik Ek

Bu dokümanda EmsalAI projesinde kullandığımız veri kaynaklarını, arama ve doğrulama yapısını, yaptığımız testleri ve karşılaştığımız sınırları kısaca özetledik.

## 1. Amacımız ve Kapsam
Hukuk bilgisi olmayan kişilerin yaşadıkları bir olayı günlük dille anlatıp hangi kanun maddelerine ve yüksek mahkeme kararlarına temas ettiğini görebilmesi, avukatların da ön araştırma süresini kısaltması için çalıştık. Şu an sistemde yalnızca **İş Hukuku** (`4857`, `1475`, `7036`), **Borçlar Hukuku** (`6098` TBK), **HMK** (`6100`) ve **Anayasa / AYM bireysel başvuru** (`2709`) alanları açık (`kapsam.py`). Ceza, aile ve idare davalarını bilerek dışarıda tuttuk.

## 2. Kullandığımız Veriler
Projede iki açık veri seti kullandık ve ikisini de sabit sürümlerden indirdik (`indir.py`, `docs/VERI.md`):
- **Mahkeme kararları (`mrfg/turkish-court-decisions`, CC0, sürüm `e9062174ad`):** Yerel indekste `20.000` Yargıtay kararı (bunun `10.268`'i hukuk dairesi, `2.841`'i aktif iş/borçlar kapsamında) ve `17.067` AYM bireysel başvuru kararı (`5.314`'ü kapsam içi) bulunuyor.
- **Kanunlar (`hasankursun/turkish-legislation-corpus`, CC-BY-4.0, sürüm `ea8d51f820`):** `899` kanun dosyası `lexagent_mevzuat.py` ile madde madde bölündü; toplam `33.169` madde satırı elde edildi.

Kararlardan hüküm/sonuç etiketlerini, atıf yapılan kanunları ve olay bölümlerini kural tabanlı olarak çıkardık (`lexagent_core.py`, `lexagent_aym.py`). Karar metinlerindeki kişi adlarını, 11 haneli sayıları ve IBAN'ları dışarı göndermeden önce `kisisel_veri_maskele()` ile maskeledik.

## 3. Arama, Ajan Akışı ve Model Seçimi
Arama tarafında iki yöntemi birlikte kullandık:
- **Kelime araması (BM25) + Anlamsal arama (`intfloat/multilingual-e5-small`):** Türkçe metinlerde ve CPU üzerinde rahat çalıştığı için `e5-small` modelini seçtik. Yargıtay kararlarında ve mevzuatta gelen sıralamaları RRF ile birleştirdik.
- **Çok adımlı akış (`emsal_ajanlari.py`, `emsal_akis.py`):**
  1. Kullanıcının yazdığı olaydan olgular, talep ve alan çıkarılır. Kritik bir tarih veya bilgi eksikse en fazla 2 tur ek soru sorulur.
  2. Olay alt sorulara bölünür (örneğin kıdem tazminatı geçiyorsa yürürlükteki `1475 m. 14`'ün atlanmaması için kod tarafında ek kontrol ekledik).
  3. İlgili kanun maddeleri getirilir ve tablodan doğrulanır.
  4. Yargıtay veya AYM kararları çekilip maskeli metin üzerinden özetlenir.
  5. Doğrulama adımında özette veya raporda yer alan esas/karar numaraları, kanun maddeleri ve tırnak içi alıntılar kaynak metinlerle karşılaştırılır. Uyumsuzluk varsa LLM özeti atılır, yerine kararın kendi metninden alıntı gösterilir. Ayrıca yüzde tahmini ve kesin hüküm ifadeleri engellenir.
  6. Son adımda doğrulanmış kaynaklardan rapor oluşturulur.

Model tarafında tek bir sağlayıcıya bağımlı kalmamak için `llm_saglayici.py` içinde Groq (`openai/gpt-oss-20b` + kota sınırında `qwen/qwen3.8-27b` ve `openai/gpt-oss-120b` geçişi), Gemini (`gemini-2.5-flash`) ve bilgisayarda internetsiz çalışan Ollama desteğini yazdık. Hiçbir API anahtarı çalışmasa bile sistem kural tabanlı yedek modla rapor üretmeye devam ediyor.

## 4. Sistem Çalışma Şeması ve Modül Ağacı

```mermaid
flowchart TD
    U["Kullanıcı Olay Anlatımı (emsal_app.py)"] --> A1["Ajan 1: Olay Analiz (emsal_ajanlari.py)"]
    A1 --> K{"Kapsam İçi mi? (İş / Borçlar / Anayasa)"}
    K -- "Hayır" --> KD["Kapsam Dışı Bilgisi"]
    K -- "Evet" --> ES{"Kritik Bilgi Eksik mi? (en fazla 2 tur)"}
    ES -- "Evet" --> SR["Kullanıcıya Ek Soru Sor"]
    SR --> A1
    ES -- "Hayır" --> A2["Ajan 2: Sorgu Planlayıcı (Alt Sorular + Kanun Filtresi)"]
    A2 --> A3["Ajan 3: Mevzuat Arama (BM25 / Vektör + Tablodan Doğrulama)"]
    A2 --> A4["Ajan 4: Emsal & AYM Arama (BM25 + e5-small + RRF)"]
    A3 --> A5["Ajan 5: Doğrulayıcı (Esas/Karar No, Madde, Alıntı Kontrolü)"]
    A4 --> A5
    A5 -- "Yetersiz Kaynak (en fazla 3 deneme)" --> A2
    A5 -- "Doğrulandı" --> A6["Ajan 6: Rapor Yazar (LLM veya Şablon Yedek Mod)"]
    A6 --> R["Doğrulanmış Kaynaklı Karar Destek Raporu"]
```

```text
EmsalAI/
├── main.py                       # Ana giriş noktası (arayüz, demo, test, veri indirme)
├── frontend/
│   ├── emsal_app.py              # 2 sekmeli Gradio arayüzü (Olay Analizi, Mini Asistan) + yüzen Mini Bot
│   └── demo.py                   # Klasik çok sekmeli demo arayüzü
├── backend/
│   ├── dava_rehberi.py           # 8 hazır dava örneği rehberi ve RAG destekli MiniAsistan
│   ├── emsal_ajanlari.py         # Ajan 1 (Olay Analiz) ve Ajan 2 (Sorgu Planlayıcı)
│   ├── emsal_akis.py             # Ajan 3-6 akışı, geri dönüş döngüsü ve halüsinasyon denetimi
│   ├── llm_saglayici.py          # Groq (çoklu model), Gemini, Ollama, Grok, OpenAI, Anthropic + yedek mod
│   ├── veri_yukle.py             # Yargıtay, Mevzuat ve AYM veri/indeks yükleyici
│   ├── kapsam.py                 # Aktif hukuk alanları ve kanun/karar filtreleme kuralları
│   ├── lexagent_core.py          # Sonuç çıkarıcı, BM25, RRF birleştirme ve istatistik
│   ├── lexagent_mevzuat.py       # Kanun metinlerini maddelere bölme ve atıf doğrulama
│   ├── lexagent_aym.py           # AYM bireysel başvuru konu/olay ve hak türü çıkarımı
│   ├── lexagent_agents.py        # KVKK kısmi maskeleme, künye ve madde doğrulama yardımcıları
│   └── indir.py / teshis.py      # Veri indirme ve veri/kapsam tanı betiği
└── docs/                         # VERI.md ve AI_TEKNIK_EKI.md
```

## 5. Testlerimiz ve Ölçümlerimiz
- **Birim ve akış testleri:** Projede yer alan 10 modülün tamamında (`lexagent_*`, `kapsam`, `llm_saglayici`, `emsal_ajanlari`, `emsal_akis`, `dava_rehberi`, `emsal_app`) sahte yanıtlarla ağsız `selftest()` testleri çalıştırıyoruz. Uydurma esas numarası (`E. 2099/77`), metinde olmayan tırnak içi alıntı ve yüzde tahmini içeren sahte çıktıları bilerek verip sistemin bunları yakaladığını doğruladık.
- **Mevzuat arama ölçümü (`gelistirme/olcumler/anlamsal_olcum_v1_sonuc.txt`):** Hazırladığımız 35 hukuk sorusunda `e5-small` anlamsal arama, ilk 10 sonuçta eski 20 soruda `18/20` (BM25 `16/20`), yeni 15 soruda `15/15` (BM25 `13/15`) doğru maddeyi buldu.
- **AYM sonuç dağılımı ölçümü (`gelistirme/olcumler/aym_olcum_v1_sonuc.txt`):** `17.067` karar üzerinde aynı gün ve bölüm kararlarını dışarıda bırakan sıkı bir-dışarıda testinde (`n=3000`) komşu karar dağılımı esas kararlarda `AUC 0.772–0.777` (Brier `0.0912–0.0960`), başvuru düzeyinde `AUC 0.782` (Brier `0.1855`) verdi.

## 6. Bilinen Sınırlılıklar
- Yalnızca Türkçe metinlerde çalışır.
- İndeks `20.000` Yargıtay kararlık örneklemdir; 9,82 milyon kararın tamamı yerel bellekte tutulmaz.
- Hazır veri paketinde mevzuat gömme dosyası ayrıca üretilmedikçe mevzuat araması yalnızca kelime eşleşmesiyle çalışır.
- Çıktılar ön değerlendirme ve araştırma amaçlıdır; hukuki danışmanlık yerine geçmez.
