# EmsalAI — yerel kurulum (v6)

Her şey bu klasörün içinde kalır: kod, Python ortamı (`.venv`) ve veri (`veri/`). Sisteme bir şey kurmaz.

## 1. Kurulum (bir kez, ~5 dk)
    bash kurulum.sh
Sonunda `KURULUM TAMAM` yazmalı.

## 2. Veriyi indir (bir kez, ~6 GB, 15–40 dk)
    bash calistir.sh indir
Kesilirse aynı komutu yeniden çalıştır; inen dosyalar atlanır. Sondaki `=== RAPOR ===` bölümünü gönder.
Çıktı ayrıca `indir_kayit.txt` dosyasına yazılır.

## 3. Demo
    bash calistir.sh demo
Tarayıcıda http://127.0.0.1:7860 açılır. Mevzuat sekmesi ve madde doğrulama, `veri/mevzuat/mevzuat_maddeler_v1.parquet`
varsa açılır (2. adım bunu üretir); yoksa demo bunlar kapalı olarak çalışır. v3'te demo madde tablosunu ham kanun metninden
(`veri/mevzuat/kanunlar_v1.parquet`) güncel bölücüyle kendisi üretir (`mevzuat_maddeler_v2.parquet`, ilk açılışta ≈5 sn).
AYM bireysel başvuru sekmesi `veri/hf_veri/data/aym_bb` varsa açılır; kararlar ilk açılışta bir kez işlenir (≈1–3 dk).

## Anlamsal mevzuat araması (v4)
`veri/mevzuat_emb_<anahtar>.npy` dosyası varsa mevzuat araması anlam benzerliğiyle yapılır; yoksa anahtar sözcükle (BM25).
Dosya adındaki anahtar, madde tablosuyla birebir eşleşmezse dosya KULLANILMAZ ve demo açılışta bunu yazar. O durumda dosyayı yeniden üret
(işlemcide ≈10–20 dk, bilgisayar o sırada yavaşlar):

    .venv/bin/python backend/gommeler_uret_v1.py veri mevzuat İlk açılışta indeks ve gömmeler hazırlanır (işlemcide 20 bin karar için
yaklaşık 20–45 dk; bilgisayar o sırada yavaşlar). Sonraki açılışlar birkaç saniyedir.

## Ayarlar (komutun önüne yazılır)
- `LEXAGENT_N=10000 bash calistir.sh demo` → daha küçük indeks (daha hızlı ilk açılış)
- `LEXAGENT_PAYLAS=1 bash calistir.sh demo` → herkese açık geçici bağlantı (gerçek müvekkil verisi girme)
- `ANTHROPIC_API_KEY=... bash calistir.sh demo` → taslaklarda isteğe bağlı LLM dil iyileştirmesi

## Bellek notu
Bu bilgisayarda ~6,6 GB RAM var. İndeks hazırlanırken tarayıcı sekmelerini ve büyük uygulamaları kapat.
