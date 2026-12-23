#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""main.py - EmsalAI ana giriş noktası.

Kullanım:
    python main.py            # Ana karar destek arayüzünü başlatır (frontend/emsal_app.py)
    python main.py --demo     # Klasik çok sekmeli demo arayüzünü başlatır (frontend/demo.py)
    python main.py --test     # Tüm backend ve frontend modül öz testlerini (10 modül) çalıştırır
    python main.py --indir    # Sabit sürümden veri ve mevzuat indirir (backend/indir.py)
    python main.py --veri-kur <tar> # Hazır veri paketini (emsalai_veri_hazir_v1.tar) veri/ içine kurar
    python main.py --gomme    # Mevzuat/AYM anlamsal gömme dosyalarını üretir
    python main.py --teshis   # Yerel veri/kapsam tanı raporunu yazdırır
"""
import importlib
import os
import runpy
import sys

KOK_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.join(KOK_DIR, "backend")
FRONTEND_DIR = os.path.join(KOK_DIR, "frontend")

for yol in (KOK_DIR, BACKEND_DIR, FRONTEND_DIR):
    if yol not in sys.path:
        sys.path.insert(0, yol)

TEST_MODULLERI = (
    "lexagent_core",
    "lexagent_mevzuat",
    "lexagent_agents",
    "lexagent_aym",
    "kapsam",
    "llm_saglayici",
    "emsal_ajanlari",
    "emsal_akis",
    "dava_rehberi",
    "emsal_app",
)


def testleri_calistir():
    for ad in TEST_MODULLERI:
        mod = importlib.import_module(ad)
        mod.selftest()
    print("TUM TESTLER GECTI")


def veri_kur(paket_yolu):
    import hashlib
    import tarfile

    if not paket_yolu or not os.path.isfile(paket_yolu):
        raise SystemExit(f"Kullanım: python main.py --veri-kur <emsalai_veri_hazir_v1.tar yolu> (bulunamadı: {paket_yolu})")
    veri_dir = os.path.join(KOK_DIR, "veri")
    os.makedirs(veri_dir, exist_ok=True)
    with tarfile.open(paket_yolu, "r") as tf:
        tf.extractall(veri_dir)
    sha_dosya = os.path.join(veri_dir, "PAKET_SHA256.txt")
    if os.path.isfile(sha_dosya):
        with open(sha_dosya, "r", encoding="utf-8") as f:
            for satir in f:
                satir = satir.strip()
                if not satir:
                    continue
                beklenen, rel = satir.split(None, 1)
                hedef = os.path.join(veri_dir, rel.strip())
                h = hashlib.sha256()
                with open(hedef, "rb") as fp:
                    for blok in iter(lambda: fp.read(8 * 1024 * 1024), b""):
                        h.update(blok)
                if h.hexdigest() != beklenen:
                    raise SystemExit(f"SHA-256 doğrulama hatası: {rel}")
        os.remove(sha_dosya)
    print("✓ Hazır veri paketi veri/ klasörüne kuruldu ve doğrulandı.")


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    komut = args[0] if args else ""

    if komut == "--test":
        testleri_calistir()
    elif komut == "--demo":
        runpy.run_path(os.path.join(FRONTEND_DIR, "demo.py"), run_name="__main__")
    elif komut == "--indir":
        runpy.run_path(os.path.join(BACKEND_DIR, "indir.py"), run_name="__main__")
    elif komut == "--veri-kur":
        veri_kur(args[1] if len(args) > 1 else "")
    elif komut == "--gomme":
        sys.argv = [os.path.join(BACKEND_DIR, "gommeler_uret_v1.py")] + (args[1:] or ["veri", "mevzuat"])
        runpy.run_path(os.path.join(BACKEND_DIR, "gommeler_uret_v1.py"), run_name="__main__")
    elif komut == "--teshis":
        import teshis
        teshis.main(args[1] if len(args) > 1 else os.path.join(KOK_DIR, "veri"))
    else:
        import emsal_app
        emsal_app.main()


if __name__ == "__main__":
    main()
