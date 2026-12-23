"""AYM serbest anlatım ölçümü için doldurulacak şablonu (xlsx) ve ayrı cevap anahtarını (csv) üretir (v1).
Kullanım: python3 aym_serbest_sablon_v1.py <aym_bb parquet> <şablon.xlsx> <anahtar.csv> [ihlal_sayısı=25] [ihlal_yok_sayısı=25]
Şablonda kararın YALNIZCA olay kısmı (maskelenmiş) bulunur; sonuç, başvuru numarası ve hüküm bulunmaz.
Cevap anahtarı (kod -> karar id, sonuç) kullanıcıya VERİLMEZ."""
import sys, os, random
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill, Border, Side
from openpyxl.worksheet.datavalidation import DataValidation
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))   # backend modülleri
import lexagent_aym as am, lexagent_agents as ag

YOL, CIKTI, ANAHTAR = sys.argv[1:4]
N_IHLAL = int(sys.argv[4]) if len(sys.argv) > 4 else 25
N_YOK = int(sys.argv[5]) if len(sys.argv) > 5 else 25
TOHUM = 20261130

d = am.aym_isle_parquet(YOL)
d = d[d["olay"].str.len() >= 500].copy()
rnd = random.Random(TOHUM)

import difflib
_secilen_metin = []

def _benzersiz(i):
    """Neredeyse aynı olay metinleri (toplu/benzer başvurular) iki kez seçilmesin: ilk 800 karakterde benzerlik < 0,6."""
    t = d.at[i, "olay"][:800]
    if any(difflib.SequenceMatcher(None, t, u).quick_ratio() > 0.6 and difflib.SequenceMatcher(None, t, u).ratio() > 0.6
           for u in _secilen_metin):
        return False
    _secilen_metin.append(t)
    return True

def sec(sonuc, n):
    """Hak türlerine yayılarak seç (tek bir türün, ör. makul sürenin, örneği doldurmasını önler); benzer metinler elenir."""
    x = d[d["sonuc"] == sonuc]
    gruplar = {k: list(v.index) for k, v in x.groupby("hak_turu")}
    for v in gruplar.values():
        rnd.shuffle(v)
    secilen = []
    while len(secilen) < n and any(gruplar.values()):
        for k in sorted(gruplar):
            while gruplar[k] and len(secilen) < n:
                i = gruplar[k].pop()
                if _benzersiz(i):
                    secilen.append(i); break
    return secilen

idx = sec("IHLAL", N_IHLAL) + sec("IHLAL_YOK", N_YOK)
rnd.shuffle(idx)
s = d.loc[idx].reset_index(drop=True)
s["kod"] = [f"A{j:02d}" for j in range(1, len(s) + 1)]

def ozet(t, n=1500):
    t = ag.kisisel_veri_maskele(" ".join(str(t).split()))
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + " …"

# ---------------- cevap anahtarı (kullanıcıya verilmez)
s[["kod", "id", "esas_no", "court", "karar_tarihi", "sonuc", "hak_turu"]].to_csv(ANAHTAR, index=False)

# ---------------- şablon
F = "Arial"
baslik = Font(name=F, bold=True, size=11, color="FFFFFF")
koyu = PatternFill("solid", fgColor="1F3A5F")
sari = PatternFill("solid", fgColor="FFF2CC")
gri = PatternFill("solid", fgColor="F2F2F2")
ince = Side(style="thin", color="BFBFBF")
cerceve = Border(left=ince, right=ince, top=ince, bottom=ince)
sar = Alignment(wrap_text=True, vertical="top")

wb = Workbook()
k = wb.active
k.title = "Nasıl doldurulur"
k.column_dimensions["A"].width = 26
k.column_dimensions["B"].width = 100
satirlar = [
    ("EmsalAI — AYM serbest anlatım şablonu (v1)", ""),
    ("", ""),
    ("Amaç", "Sistemin, bir kişinin kendi sade sözleriyle anlattığı olaydan benzer AYM kararlarını bulup bulamadığını ölçmek."),
    ("Ne yapacaksınız", "‘Anlatımlar’ sayfasında her satırdaki ‘Olay özeti’ni okuyun. Sarı ‘Sizin anlatımınız’ hücresine, bu olayı size bir "
                        "müvekkil anlatıyormuş gibi 1–3 cümleyle KENDİ SÖZLERİNİZLE yazın."),
    ("Kurallar", "1) Metinden cümle kopyalamayın; kısa ve günlük dille yazın.\n"
                 "2) Sonuç hakkında tahmin yazmayın (‘ihlal edilmiştir’ gibi).\n"
                 "3) Kararı internette aramayın.\n"
                 "4) Hangi hakkın çiğnendiğini düşündüğünüzü yazabilirsiniz (ör. ‘dava çok uzun sürdü’, ‘tutukluluğum uzadı’).\n"
                 "5) Anlamadığınız bir satırı boş bırakıp ‘Not’ sütununa ‘atladım’ yazabilirsiniz."),
    ("Yalnızca bu hücreleri düzenleyin", "‘Anlatımlar’ sayfasındaki SARI hücreler (D sütunu) ve isteğe bağlı ‘Not’ (E sütunu). Diğer sütunlara dokunmayın."),
    ("Örnek (puanlanmaz)", "Olay özeti: ‘Başvurucu 2009’da alacak davası açmış; dava ilk derece, istinaf ve Yargıtay aşamalarıyla 2019’da "
                           "kesinleşmiştir…’\nSizin anlatımınız: ‘Açtığım alacak davası on yıl sürdü, duruşmalar sürekli ertelendi. "
                           "Bu kadar uzun sürmesi hakkımı çiğnedi.’"),
    ("Doldurulan satır", "=COUNTA(Anlatımlar!D2:D51)&\" / 50\""),
    ("Gizlilik", "Olay özetlerindeki kişi adları kısmen maskelenmiştir; tam anonimlik garanti edilmez. Dosyayı paylaşmayın."),
    ("Bitince", "Dosyayı kaydedip geri gönderin. Ölçüm, sonuçları sizin görmediğiniz ayrı bir cevap anahtarıyla karşılaştırarak yapılır."),
]
for r, (a, b) in enumerate(satirlar, start=1):
    k.cell(r, 1, a).font = Font(name=F, bold=True, size=14 if r == 1 else 11)
    c = k.cell(r, 2, b); c.font = Font(name=F, size=11); c.alignment = sar
    k.cell(r, 1).alignment = sar
    if a == "Doldurulan satır":
        c.font = Font(name=F, size=11, bold=True)
for r, h in [(4, 45), (5, 105), (6, 32), (7, 75), (9, 32), (10, 32)]:
    k.row_dimensions[r].height = h

w = wb.create_sheet("Anlatımlar")
basliklar = ["Sıra", "Kod", "Olay özeti (okuyun)", "Sizin anlatımınız (doldurun)", "Not (isteğe bağlı)"]
genislik = [6, 7, 95, 60, 22]
for j, (h, g) in enumerate(zip(basliklar, genislik), start=1):
    c = w.cell(1, j, h); c.font = baslik; c.fill = koyu; c.alignment = Alignment(vertical="center", wrap_text=True); c.border = cerceve
    w.column_dimensions[chr(64 + j)].width = g
w.row_dimensions[1].height = 22
for i, r in s.iterrows():
    satir = i + 2
    deger = [i + 1, r["kod"], ozet(r["olay"]), None, None]
    for j, v in enumerate(deger, start=1):
        c = w.cell(satir, j, v); c.font = Font(name=F, size=10); c.alignment = sar; c.border = cerceve
        if j in (1, 2, 3):
            c.fill = gri
    w.cell(satir, 4).fill = sari
    w.row_dimensions[satir].height = 230
w.freeze_panes = "D2"
dv = DataValidation(type="textLength", operator="lessThanOrEqual", formula1="600", allow_blank=True,
                    errorTitle="Çok uzun", error="Lütfen en fazla 600 karakterlik kısa bir anlatım yazın.")
w.add_data_validation(dv); dv.add(f"D2:D{len(s) + 1}")
wb.active = 1
wb.save(CIKTI)
print(f"Şablon: {CIKTI} ({len(s)} satır: {N_IHLAL} ihlal + {N_YOK} ihlal yok, karışık) | anahtar: {ANAHTAR}")
print("Hak türü dağılımı:", s["hak_turu"].value_counts().to_dict())
