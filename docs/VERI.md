# Veri rehberi

**Kısa kural:** Git deposunda yalnızca **kod** durur. Veri iki yoldan gelir: **hazır veri paketi** deponun Release ekinde paylaşılır (çalıştırmak için yeterli); **ham veri setinin tamamı** gerekirse `backend/indir.py` ile projenin sabit sürümünden indirilir.

Neden veri git'e girmez:
- **Boyut:** Karar veri seti ≈5,5 GB. GitHub tek dosyada 100 MB'ı kabul etmez, depo başına birkaç GB önerir.
- **Kişisel veri (KVKK):** Karar metinlerinde maskelenmemiş adlar var, özellikle AYM başvurucuları.
- **Lisans:** Kaynaklar zaten herkese açık. Kopyasını tutmak yerine kaynağa ve sürüme atıf yapmak hem doğru hem daha güvenli.

## Sırayla: veriyi başka bir bilgisayarda kurmak

| Adım | Kim | Komut | Ne olur |
|---|---|---|---|
| 1 | Veri sahibi (bir kez) | `bash veri_paketle.sh` | Hesaplanmış dosyalar `emsalai_veri_hazir_v1.tar` paketinde toplanır (madde tablosu, AYM tablosu, Yargıtay arama indeksi + gömmeleri, ham kanun metni) ve SHA-256 listesi eklenir |
| 2 | Veri sahibi (bir kez) | GitHub → **Releases → Draft a new release** → etiket `veri-v1` → `.tar` dosyasını sürükle | Paket deponun Release ekine yüklenir (dosya başına en çok 2 GB; depo boyutuna sayılmaz) |
| 3 | Kullanıcı | `pip install -r requirements.txt` veya `bash kurulum.sh` | Bağımlılıklar kurulur |
| 4 | Kullanıcı | Release sayfasından `.tar`'ı indir → `python main.py --veri-kur <tar yolu>` (Linux: `bash veri_kur.sh <tar yolu>`) | Paket `veri/` klasörüne açılır, her dosya SHA-256 ile doğrulanır |
| 5 | Kullanıcı | `python main.py` veya `bash calistir.sh demo` | Uygulama hazır veriyle hemen açılır; saatlik hesaplama gerekmez |
| 6 (isteğe bağlı) | Kullanıcı | `python main.py --indir` | Ham karar veri setinin tamamı (≈6 GB, 15–40 dk) **sabit sürümden** iner; yeni ölçüm/işleme için gerekir |

Ham veri olmadan çalışmayanlar yalnızca yeni işleme ve ölçüm betikleridir (`gelistirme/`). Demo ve tüm sekmeler hazır paketle çalışır.
Adım 6 yarıda kesilirse aynı komut yeniden çalıştırılır; tamamlanmış dosyalar atlanır.

## Kaynaklar, sürümler ve lisanslar

| Veri | Kaynak | Bilinen sürüm (2026-11-30) | Lisans | Not |
|---|---|---|---|---|
| Karar veri seti (Yargıtay 9,82 M, UYAP emsal 816 bin, Danıştay 387 bin, AYM bireysel başvuru 17.067, AYM norm 5.563) | Hugging Face `mrfg/turkish-court-decisions` | `e9062174ad` | CC0 | 30 parquet dosyası; maskeleme kısmi |
| Yürürlükteki kanunlar (899) | Hugging Face `hasankursun/turkish-legislation-corpus` | `ea8d51f820` | **CC-BY-4.0 (atıf zorunlu)** | mevzuat.gov.tr kaynaklı; resmî metin değildir |

`indir.py` bu **sabit sürümleri** indirir (tam kimlikler `indir.py` içinde `REV_SABIT`, `MEV_REV_SABIT`); böylece herkes birebir aynı veriyle çalışır ve hazır paketteki dosyalar her bilgisayarda eşleşir.
Sabit sürüm kaynakta bulunamazsa uyarı verip en güncel sürüme geçer. Bilerek güncel sürüm istenirse: `LEXAGENT_HF_SURUM=en_guncel LEXAGENT_HF_MEVZUAT_SURUM=en_guncel bash calistir.sh indir`
(o durumda hazır gömme dosyası eşleşmeyebilir; demo bunu fark edip anahtar sözcük aramasına geçer, `gommeler_uret_v1.py` ile yeniden üretilir).

## Hazır paketin içeriği

| Dosya | Yaklaşık boyut | Olmasaydı |
|---|---|---|
| `pilot_islenmis_yerel.parquet` + `emb_*.npy` (20 bin Yargıtay kararı) | ≈60 MB | demo ham veriden 15–40 dk'da üretir |
| `mevzuat/mevzuat_maddeler_v2.parquet`, `mevzuat/kanunlar_v1.parquet` | ≈27 MB | `indir` + demo ≈10 sn |
| `aym_islenmis_v1.parquet` | ≈25 MB | ham AYM dosyasından ≈30 sn |
| `mevzuat_emb_*.npy` | ≈25 MB | `gommeler_uret_v1.py` ≈15 dk |

Kişisel veri notu: paket karar metni parçaları içerir (kısmen maskeli) ve yalnızca araştırma/eğitim amaçlı kullanılmalıdır.

## Asla yüklenmeyecekler

- `veri/` klasörünün içeriği (yalnızca `veri/README.md` depodadır). Hazır paket koda değil Release ekine konur.
- `~/hf_veri/yargitay_1962_2026`: farklı bir set, maskesiz, lisansı belirsiz. Projede kullanılmaz.
- `gelistirme/olcumler/*anahtar*.csv`: AYM serbest anlatım ölçümünün cevap anahtarı. Gören kişi ölçümü bozar.
- Doldurulmuş şablonlar (`*.xlsx`): kısmen maskeli karar metinleri ve kişisel yazım içerir.
- API anahtarları (`ANTHROPIC_API_KEY` vb.): ortam değişkeni olarak verilir, dosyaya yazılmaz.

Bunların hepsi `.gitignore` ile dışarıda tutulur. Yine de `git add` öncesinde `git status` ile kontrol edin.
