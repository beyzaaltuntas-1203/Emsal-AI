#!/usr/bin/env bash
# Hazır (hesaplanmış) veri dosyalarını tek pakette toplar: proje arkadaşı demoyu saatlerce hesaplama yapmadan açabilsin.
# Ham karar veri seti pakete GİRMEZ (≈5,5 GB); arkadaş onu 'bash calistir.sh indir' ile aynı sabit sürümden indirir.
# Kullanım:  bash veri_paketle.sh            → emsalai_veri_hazir_v1.tar  (+ .sha256)
set -e
cd "$(dirname "$0")"
AD=${1:-emsalai_veri_hazir_v1}
[ -d veri ] || { echo "⛔ veri/ klasörü yok. Önce: bash calistir.sh indir && bash calistir.sh demo"; exit 1; }
cd veri
DOSYALAR=()
for d in mevzuat/kanunlar_v1.parquet mevzuat/mevzuat_maddeler_v2.parquet aym_islenmis_v1.parquet pilot_islenmis_yerel.parquet \
         veri_raporu_v1.json hf_veri/manifest_v1.json; do
  [ -f "$d" ] && DOSYALAR+=("$d") || echo "  (yok, atlandı: $d)"
done
for d in emb_*.npy mevzuat_emb_*.npy; do [ -f "$d" ] && DOSYALAR+=("$d"); done
[ ${#DOSYALAR[@]} -gt 0 ] || { echo "⛔ Paketlenecek dosya bulunamadı."; exit 1; }
sha256sum "${DOSYALAR[@]}" > PAKET_SHA256.txt
tar -cf "../$AD.tar" PAKET_SHA256.txt "${DOSYALAR[@]}"
rm -f PAKET_SHA256.txt
cd ..
sha256sum "$AD.tar" > "$AD.tar.sha256"
echo "Paket: $AD.tar ($(du -h "$AD.tar" | cut -f1)) — içerik:"
tar -tvf "$AD.tar" | awk '{printf "  %8.1f MB  %s\n", $3/1048576, $6}'
echo "GitHub'da: Releases → Draft a new release → etiket 'veri-v1' → bu .tar dosyasını sürükleyip bırak (en çok 2 GB)."
