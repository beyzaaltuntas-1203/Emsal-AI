# veri/ — bu klasörün içeriği GitHub'a yüklenmez

Hazır paket (`bash veri_kur.sh <tar>`) ya da `bash calistir.sh indir` + ilk `bash calistir.sh demo` buraya şunları koyar:

| Dosya / klasör | Ne | Nasıl oluşur |
|---|---|---|
| `hf_veri/data/<klasör>/*.parquet`, `hf_veri/manifest_v1.json` | Karar veri seti (≈5,5 GB) | `indir.py` (Hugging Face) |
| `mevzuat/kanunlar_v1.parquet` | Ham kanun metinleri | `indir.py` |
| `mevzuat/mevzuat_maddeler_v2.parquet` | Madde tablosu | demo ilk açılışta üretir (≈10 sn) |
| `aym_islenmis_v1.parquet` | İşlenmiş AYM kararları | demo ilk açılışta üretir (≈30 sn) |
| `pilot_islenmis_yerel.parquet`, `emb_<anahtar>.npy` | Yargıtay arama indeksi + gömmeleri | demo ilk açılışta üretir (≈15–40 dk) |
| `mevzuat_emb_<anahtar>.npy` | Anlamsal mevzuat araması | `python gommeler_uret_v1.py veri mevzuat` (≈15 dk) ya da hazır dosya |
| `veri_raporu_v1.json` | İndirme raporu | `indir.py` |

Ayrıntı: `docs/VERI.md`.
