"""AYM serbest anlatım ölçümü için doldurulacak şablonu (xlsx) ve ayrı cevap anahtarını (csv) üretir (v1).
Kullanım: python3 aym_serbest_sablon_v2.py <aym_bb parquet> <şablon_v2.xlsx> <anahtar_v1.csv> <anahtar_v2.csv>
v2: v1 ile AYNI 50 karar (anahtar_v1'den okunur); kullanıcı geri bildirimi üzerine 'Başvurunun konusu' sütunu eklendi ve olay özeti
3.000 karaktere uzatıldı (kalıp giriş cümlesi ve konu tekrarı atılır).
Şablonda kararın YALNIZCA olay kısmı (maskelenmiş) bulunur; sonuç, başvuru numarası ve hüküm bulunmaz.
Cevap anahtarı (kod -> karar id, sonuç) kullanıcıya VERİLMEZ."""
import sys, os, random, re
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill, Border, Side
from openpyxl.worksheet.datavalidation import DataValidation
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))   # backend modülleri
import lexagent_aym as am, lexagent_agents as ag

YOL, CIKTI, ANAHTAR_V1, ANAHTAR = sys.argv[1:5]

d = am.aym_isle_parquet(YOL, olay_maks=6000).set_index("id")
k_eski = pd.read_csv(ANAHTAR_V1)
s = d.loc[k_eski["id"]].reset_index()
s["kod"] = list(k_eski["kod"])
assert list(s["sonuc"]) == list(k_eski["sonuc"]), "anahtar ile veri uyuşmuyor"

_KALIP = re.compile(r"^(?:[A-Z]\.\s*Olaylar\s*)?\d{1,2}\.\s*Başvuru\s+formu[^:]{0,200}?(?:özetle|şöyledir)[^:]{0,40}:\s*", re.I)

def _kes(t, n):
    t = ag.kisisel_veri_maskele(" ".join(str(t).split()))
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + " …"

def konu_olay(konu, olay):
    """(konu sütunu, olay sütunu). Kısa biçimli kararlarda olay metni '1. Başvuru, … ilişkindir. 2. …' diye konuyla başlar:
    o zaman konu = 1. paragraf, olay = 2. paragraftan sonrası. Kesim karakter sayısıyla DEĞİL paragraf numarasıyla yapılır."""
    k = " ".join(str(konu).split()); o = " ".join(str(olay).split())
    if o[:60] and k[:60] == o[:60]:
        m = re.search(r"\s2\.\s", o)
        k, o = (o[:m.start()], o[m.end() - 3:]) if m else (k, "")
    o = _KALIP.sub("", o).strip()
    return _kes(k, 700), (_kes(o, 3000) if o else "(Bu kararda ayrı bir olay bölümü yok; yalnızca konu metnini okuyun.)")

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
    ("EmsalAI — AYM serbest anlatım şablonu (v2)", ""),
    ("", ""),
    ("Amaç", "Sistemin, bir kişinin kendi sade sözleriyle anlattığı olaydan benzer AYM kararlarını bulup bulamadığını ölçmek."),
    ("Ne yapacaksınız", "‘Anlatımlar’ sayfasında her satırda önce ‘Başvurunun konusu’nu (kişi neden başvurmuş), sonra ‘Olay özeti’ni okuyun. "
                        "Sarı ‘Sizin anlatımınız’ hücresine, bu olayı size bir müvekkil anlatıyormuş gibi 1–3 cümleyle KENDİ SÖZLERİNİZLE yazın."),
    ("Kurallar", "1) Konu ya da olay metninden cümle kopyalamayın; kısa ve günlük dille yazın.\n"
                 "2) Sonuç hakkında tahmin yazmayın (‘ihlal edilmiştir’ gibi).\n"
                 "3) Kararı internette aramayın.\n"
                 "4) Hangi hakkın çiğnendiğini düşündüğünüzü yazabilirsiniz (ör. ‘dava çok uzun sürdü’, ‘tutukluluğum uzadı’).\n"
                 "5) Anlamadığınız bir satırı boş bırakıp ‘Not’ sütununa ‘atladım’ yazabilirsiniz."),
    ("Yalnızca bu hücreleri düzenleyin", "‘Anlatımlar’ sayfasındaki SARI hücreler (E sütunu) ve isteğe bağlı ‘Not’ (F sütunu). Diğer sütunlara dokunmayın."),
    ("Örnek (puanlanmaz)", "Başvurunun konusu: ‘Başvuru, makul sürede yargılanma hakkının ihlal edildiği iddiasına ilişkindir.’\nOlay özeti: ‘Başvurucu 2009’da alacak davası açmış; dava ilk derece, istinaf ve Yargıtay aşamalarıyla 2019’da "
                           "kesinleşmiştir…’\nSizin anlatımınız: ‘Açtığım alacak davası on yıl sürdü, duruşmalar sürekli ertelendi. "
                           "Bu kadar uzun sürmesi hakkımı çiğnedi.’"),
    ("Doldurulan satır", "=COUNTA(Anlatımlar!E2:E51)&\" / 50\""),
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
basliklar = ["Sıra", "Kod", "Başvurunun konusu (neden başvurmuş)", "Olay özeti (okuyun)", "Sizin anlatımınız (doldurun)", "Not (isteğe bağlı)"]
genislik = [6, 7, 38, 90, 55, 18]
for j, (h, g) in enumerate(zip(basliklar, genislik), start=1):
    c = w.cell(1, j, h); c.font = baslik; c.fill = koyu; c.alignment = Alignment(vertical="center", wrap_text=True); c.border = cerceve
    w.column_dimensions[chr(64 + j)].width = g
w.row_dimensions[1].height = 22
for i, r in s.iterrows():
    satir = i + 2
    kc, oc = konu_olay(r["konu"], r["olay"])
    deger = [i + 1, r["kod"], kc, oc, None, None]
    for j, v in enumerate(deger, start=1):
        c = w.cell(satir, j, v); c.font = Font(name=F, size=10); c.alignment = sar; c.border = cerceve
        if j in (1, 2, 3, 4):
            c.fill = gri
    w.cell(satir, 3).font = Font(name=F, size=10, bold=True)
    w.cell(satir, 5).fill = sari
    w.row_dimensions[satir].height = 330
w.freeze_panes = "E2"
dv = DataValidation(type="textLength", operator="lessThanOrEqual", formula1="600", allow_blank=True,
                    errorTitle="Çok uzun", error="Lütfen en fazla 600 karakterlik kısa bir anlatım yazın.")
w.add_data_validation(dv); dv.add(f"E2:E{len(s) + 1}")
wb.active = 1
wb.save(CIKTI)
print(f"Şablon: {CIKTI} ({len(s)} satır, v1 ile aynı kararlar) | anahtar: {ANAHTAR}")
print("Hak türü dağılımı:", s["hak_turu"].value_counts().to_dict())
