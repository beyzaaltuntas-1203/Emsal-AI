#!/usr/bin/env bash
# veri_paketle.sh ile üretilmiş hazır veri paketini veri/ klasörüne açar ve her dosyayı SHA-256 ile doğrular.
# Kullanım:  bash veri_kur.sh ~/Downloads/emsalai_veri_hazir_v1.tar
set -e
cd "$(dirname "$0")"
PAKET="$1"
[ -f "$PAKET" ] || { echo "Kullanım: bash veri_kur.sh <emsalai_veri_hazir_v1.tar yolu>"; exit 1; }
mkdir -p veri
tar -xf "$PAKET" -C veri
( cd veri && sha256sum -c --quiet PAKET_SHA256.txt ) && echo "✓ Tüm dosyalar doğrulandı." || { echo "⛔ Doğrulama başarısız: paket bozuk ya da eksik inmiş. Yeniden indirin."; exit 1; }
rm -f veri/PAKET_SHA256.txt
echo "Hazır veri kuruldu. Ham karar veri seti için (henüz yapılmadıysa): bash calistir.sh indir"
