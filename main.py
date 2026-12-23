#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""main.py - EmsalAI ana giriş noktası.

Kullanım:
    python main.py            # Ana karar destek arayüzünü başlatır (frontend/emsal_app.py)
    python main.py --demo     # Klasik çok sekmeli demo arayüzünü başlatır (frontend/demo.py)
    python main.py --test     # Tüm backend ve frontend modül öz testlerini (10 modül) çalıştırır
    python main.py --indir    # Sabit sürümden veri ve mevzuat indirir (backend/indir.py)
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


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    komut = args[0] if args else ""

    if komut == "--test":
        testleri_calistir()
    elif komut == "--demo":
        runpy.run_path(os.path.join(FRONTEND_DIR, "demo.py"), run_name="__main__")
    elif komut == "--indir":
        runpy.run_path(os.path.join(BACKEND_DIR, "indir.py"), run_name="__main__")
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
