# EmsalAI

Türk hukuku için emsal ve mevzuat arama, sözleşme ön tarama ve dilekçe taslağı üreten **karar destek ve ön değerlendirme** sistemi (taslak).
Hukuki danışmanlık değildir; her çıktı bir avukat tarafından doğrulanmalıdır.

## Ne yapar

| Sekme | İş |
|---|---|
| Emsal kararlar | Olay anlatımına göre benzer Yargıtay kararları ve sonuç dağılımı (tahmin değil) |
| AYM başvuruları | Benzer Anayasa Mahkemesi bireysel başvuru kararları: ihlal / ihlal yok / kabul edilemez dağılımı |
| Mevzuat | `TBK 344` gibi doğrudan madde getirme ya da konuyla (anlamsal) madde arama |
| Sözleşme tarama | Dikkat gerektiren maddeleri ve ilgili olabilecek kanun maddelerini işaretler |
| Dilekçe taslağı | Yalnızca doğrulanmış emsal ve madde atıflarıyla iskelet taslak |
| Genel arama | Girdiyi uygun modüle yönlendirir |

Değişmez kurallar:
- **Sıfır halüsinasyon:** Her atıf gerçek bir karara ya da maddeye dayanır; doğrulanamayan atıf işaretlenir.
- **"Kazanma olasılığı" yoktur:** Yalnızca benzer kararların dağılımı gösterilir; n < 20 ise sayı gösterilmez.
- **Kişisel veriler** kısmen maskelenir.

## Kurulum ve Çalıştırma

### Windows (önerilen karar destek arayüzü: `emsal_app.py`)

```bat
calistir_windows.bat          # 6 ajanlı RAG karar destek arayüzü (http://127.0.0.1:7861)
calistir_windows.bat demo     # Çok sekmeli arama/sözleşme/dilekçe arayüzü (http://127.0.0.1:7860)
calistir_windows.bat test     # Tüm modül öz testlerini çalıştırır
calistir_windows.bat gomme    # Mevzuat için anlamsal arama gömme dosyasını üretir
```

API anahtarlarını (`.env` dosyası üzerinden veya `emsal_app.py` arayüzündeki **API Anahtarı ve Model Ayarları** bölümünden) ekleyebilirsiniz. Örnek yapılandırma: [.env.example](.env.example).
Ücretsiz seçenekler dahil desteklenen sağlayıcılar (`LLM_SAGLAYICI=otomatik` sırayla dener): `GEMINI_API_KEY` (ücretsiz katman var, varsayılan `gemini-2.5-flash`), `GROQ_API_KEY` (ücretsiz katman var, `openai/gpt-oss-20b`), `OLLAMA_MODEL` (yerel, %100 ücretsiz ve anahtarsız), `XAI_API_KEY` (`grok-3-mini`), `OPENAI_API_KEY` (`gpt-4o-mini`), `ANTHROPIC_API_KEY` (`claude-sonnet-4-20250514`). Hiçbiri yoksa sistem kural tabanlı yedek modda çalışır.

### Kurulum (Linux)

```bash
git clone https://github.com/<kullanici-adi>/EmsalAI.git && cd EmsalAI
bash kurulum.sh                                   # .venv kurar, öz testleri çalıştırır → sonunda "KURULUM TAMAM"
bash veri_kur.sh ~/Downloads/emsalai_veri_hazir_v1.tar   # hazır veri paketi (GitHub → Releases → veri-v1)
bash calistir.sh demo                             # http://127.0.0.1:7860
```

Hazır veri paketi demoyu hemen açmaya yeter. Ham karar veri setinin tamamı (≈6 GB) isteğe bağlıdır:
`bash calistir.sh indir` ile projenin kullandığı **sabit sürümden** indirilir. Ayrıntı: `docs/VERI.md`. Bellek notu: ilk açılışta indeks hazırlanırken ≈2–3 GB boş RAM gerekir.

Ayarlar (komutun önüne yazılır): `LEXAGENT_N=10000` daha küçük Yargıtay indeksi · `LEXAGENT_PORT=7861` başka port · `ANTHROPIC_API_KEY=...` taslakta isteğe bağlı dil iyileştirme.

## Klasör düzeni

```
demo.py, indir.py          ← ÜRETİLİR (gelistirme/gen_*.py). Elle düzenlemeyin; üreteci düzenleyip yeniden üretin
kurulum.sh, calistir.sh    ← ÜRETİLİR (gelistirme/gen_yerel.py)
lexagent_core.py           ← sonuç çıkarıcı, BM25, istatistik
lexagent_mevzuat.py        ← kanun metnini maddelere bölme, madde arama
lexagent_agents.py         ← ajanlar: koordinatör, araştırmacı, denetçi, yazım
lexagent_aym.py            ← AYM bireysel başvuru: sonuç, olay/konu, dağılım
gommeler_uret_v1.py        ← anlamsal arama gömmeleri
gelistirme/                ← üreteçler, test düzenekleri, ölçüm betikleri, Colab defterleri, ölçüm sonuçları
docs/VERI.md               ← veri rehberi
veri_paketle.sh, veri_kur.sh ← hazır veri paketini oluşturma / kurma
```

Modüllerin **tek kaynağı depo köküdür**. Colab defterleri ve `demo.py` bu dosyalardan üretilir.
İç dosya ve ayar adları (`lexagent_*.py`, `LEXAGENT_*` ortam değişkenleri) projenin ilk adından kalmadır; mevcut kurulumlar ve önbellekler bozulmasın diye değiştirilmedi.

## Değişiklik yaparken (iki kişilik çalışma)

1. `main` dalına doğrudan yazmayın. Her iş için dal açın: `git switch -c ozellik/kisa-ad`.
2. Mantık değişikliği → ilgili modül ya da `gelistirme/gen_demo.py`. Ardından yeniden üretin:
   ```bash
   .venv/bin/python gelistirme/gen_demo.py gelistirme/defterler/emsalai_demo_v7.ipynb   # YENİ sürüm adı
   .venv/bin/python gelistirme/gen_yerel.py gelistirme/defterler/emsalai_demo_v7.ipynb gelistirme/defterler/lexagent_veri_indir_v1.ipynb .
   ```
3. Testler (GitHub da her değişiklikte otomatik çalıştırır):
   ```bash
   for m in lexagent_core lexagent_mevzuat lexagent_agents lexagent_aym; do .venv/bin/python -c "import $m; $m.selftest()"; done
   .venv/bin/python gelistirme/harness_demo.py $PWD/gelistirme/defterler/emsalai_demo_v6.ipynb mini
   .venv/bin/python gelistirme/harness_yerel.py $PWD
   ```
4. Bölme ya da AYM çıkarma mantığını değiştirirseniz `BOLUCU_SURUM` / `ISLEME_SURUM` değerini artırın; önbellekler ve gömme dosyaları buna bağlıdır.
5. Pull request açın; diğer kişi gözden geçirip birleştirsin.
6. Teslim edilen her dosya (defter, paket) **yeni bir sürüm adı** alır; eski adlar yeniden kullanılmaz.

## Lisans

Henüz bir lisans seçilmedi; bu nedenle kod varsayılan olarak **tüm hakları saklıdır**. Depo özel (private) tutulmalıdır. Ticarileşme düşünüldüğü için lisans, KVKK ve veri lisansları bir hukukçuyla değerlendirilmelidir.

Veri atfı: kararlar `mrfg/turkish-court-decisions` (CC0); mevzuat `hasankursun/turkish-legislation-corpus` (CC-BY-4.0, mevzuat.gov.tr kaynaklı).
