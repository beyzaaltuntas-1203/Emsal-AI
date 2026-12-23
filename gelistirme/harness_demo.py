"""Colab taklidi: sahte google.colab / huggingface_hub, sahte Drive; defter hücrelerini sırayla çalıştırır.
Kullanım: python3 harness_demo.py <defter> <senaryo: mini|drive>"""
import json, sys, os, types, random, shutil, re
import pandas as pd, numpy as np

NB, SENARYO = sys.argv[1], sys.argv[2]
KOK = os.path.dirname(os.path.abspath(__file__)) + f"/h_{SENARYO}"
shutil.rmtree(KOK, ignore_errors=True); os.makedirs(KOK + "/run"); os.makedirs(KOK + "/drive")
os.chdir(KOK + "/run"); sys.path.insert(0, KOK + "/run")

# ---- sahte karar metinleri
random.seed(1)
SON = {"ONAMA": "Açıklanan nedenlerle temyiz itirazlarının reddiyle usul ve yasaya uygun olan hükmün ONANMASINA, {t} tarihinde oybirliğiyle karar verildi.",
       "BOZMA": "Yukarıda açıklanan nedenlerle hükmün BOZULMASINA, {t} tarihinde oybirliğiyle karar verildi.",
       "IADE": "Eksikliğin giderilmesi için dosyanın mahalline İADESİNE, {t} tarihinde oybirliğiyle karar verildi."}
KONU = {"9. Hukuk Dairesi": "Davacı işçi, iş sözleşmesinin işverence haklı neden olmadan feshedildiğini ileri sürerek kıdem tazminatı, ihbar tazminatı ve fazla mesai alacağının tahsilini istemiştir. Davalı işveren, feshin performans düşüklüğü nedeniyle haklı olduğunu savunmuştur. 4857 sayılı Kanun ve HMK 297 uyarınca",
        "3. Hukuk Dairesi": "Davacı kiraya veren, kiracının kira bedelini ödemediğini, ihtarnameye rağmen temerrüdün sürdüğünü ileri sürerek tahliye ve kira alacağı istemiştir. TBK 315 ve İİK 269 uyarınca",
        "12. Ceza Dairesi": "Sanık hakkında taksirle yaralama suçundan kurulan mahkumiyet hükmü temyiz edilmiştir. TCK 89 ve TCK 53 uyarınca"}
rows = []
for i in range(400):
    court = random.choice(list(KONU))
    s = random.choices(list(SON), weights=[6, 3, 1])[0]
    yil = random.randint(2015, 2022)
    metin = (f"{court} {yil-1}/{1000+i} E. , {yil}/{5000+i} K.\n\n\"İçtihat Metni\"\nMAHKEMESİ : İlk Derece\n\n"
             + KONU[court] + f" davacı Ahmet Yılmaz{i} vekili tarafından dava açılmış; mahkemece kararın verildiği anlaşılmıştır. "
             + "Dosyadaki yazılara, kararın dayandığı delillerle gerektirici sebeplere göre incelendi. " * 3 + "\n"
             + SON[s].format(t=f"12.03.{yil}"))
    rows.append({"id": f"y{i}", "source": "yargitay", "court": court, "esas_no": f"{yil-1}/{1000+i}", "karar_no": f"{yil}/{5000+i}",
                 "karar_tarihi": f"{yil}-03-12", "year": yil, "month": 3, "text": metin})
HAM = pd.DataFrame(rows)
hf_dosya = KOK + "/hf_00016.parquet"
HAM.to_parquet(hf_dosya, row_group_size=100)

# ---- sahte mevzuat tablosu (yalnızca 'drive' senaryosunda; 'mini' mevzuatsız yolu sınar)
#      v1.0 indirme defterinin yazacağı biçimde: kanun numarası okunamayan bir kayıt kanun_no sütununu float yapar.
if SENARYO == "drive":
    import importlib.util
    sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))   # lexagent_mevzuat backend/lexagent_core'u içe aktarır
    _sp = importlib.util.spec_from_file_location("_mz_h", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend", "lexagent_mevzuat.py"))
    _mz = importlib.util.module_from_spec(_sp); _sp.loader.exec_module(_mz)
    def _k(ad, no, mm):
        return f"{ad}\nKanun Numarası : {no}\nKabul Tarihi : 1/1/2011\n" + "".join(f"{b}\nMADDE {n}- {m}\n" for n, b, m in mm)
    _kan = pd.DataFrame({"url": ["u1", "u2", "u3", "u4", "u5"], "text": [
        _k("TÜRK BORÇLAR KANUNU", 6098, [("179", "Ceza koşulu", "Bir sözleşmenin hiç veya gereği gibi ifa edilmemesi durumu için bir ceza kararlaştırılmışsa..."),
                                         ("182", "Miktarı", "Taraflar ceza koşulunun miktarını serbestçe belirleyebilirler. Hâkim aşırı gördüğü ceza koşulunu kendiliğinden indirir."),
                                         ("115", "Sorumluluktan kurtulma anlaşması", "Borçlunun ağır kusurundan sorumlu olmayacağına ilişkin önceden yapılan anlaşma kesin olarak hükümsüzdür."),
                                         ("315", "Ödememe", "Kiracı, kira bedelini ödeme borcunu ifa etmezse kiraya veren süre verebilir."),
                                         ("344", "Kira bedelinin belirlenmesi", "Kira bedeli tüketici fiyat endeksindeki on iki aylık ortalamalara göre değişim oranını geçmemek koşuluyla...")]),
        _k("HUKUK MUHAKEMELERİ KANUNU", 6100, [("297", "Hükmün kapsamı", "Hüküm, Türk Milleti adına verilir ve aşağıdaki hususları kapsar...")]),
        _k("TÜRK CEZA KANUNU", 5237, [("89", "Taksirle yaralama", "Taksirle başkasının vücuduna acı veren...")]),
        _k("İŞ KANUNU", 4857, [("17", "Süreli fesih", "Belirsiz süreli iş sözleşmelerinin feshinden önce durumun diğer tarafa bildirilmesi gerekir.")]),
        "ADSIZ YÖNETMELİK METNİ\nMADDE 1- Kanun numarası olmayan kayıt.\n"]})
    _tab = _mz.maddeler_tablosu(_kan)
    _tab["kanun_no"] = _tab["kanun_no"].astype(float)
    _tab["anahtar"] = _tab.apply(lambda x: f"{x['kanun_no']}|{x['tur']}|{x['madde_no']}", axis=1)
    os.makedirs(KOK + "/drive/mevzuat"); _tab.to_parquet(KOK + "/drive/mevzuat/mevzuat_maddeler_v1.parquet")
    _kan.to_parquet(KOK + "/drive/mevzuat/kanunlar_v1.parquet")     # demo v2 tablosunu bundan kendisi üretmeli

# ---- sahte AYM bireysel başvuru dosyası ('drive' senaryosu); 'mini' AYM'siz yolu sınar
if SENARYO == "drive":
    _ay = []
    for i in range(60):
        ihl = i % 4 != 0
        mak = i < 40
        konu = ("1. Başvuru, makul sürede yargılanma hakkının ihlal edildiği iddiasına ilişkindir." if mak
                else "1. Başvuru, ifade özgürlüğünün ihlal edildiği iddiasına ilişkindir.")
        olay = ("Başvurucu Murat KARAASLAN alacak davası açmıştır. Dava ilk derece, istinaf ve Yargıtay aşamalarıyla dokuz yıl sürmüştür." if mak
                else "Başvurucu bir gazetede yazdığı makale nedeniyle cezalandırılmıştır.")
        hk = ("A. Makul sürede yargılanma hakkının İHLAL EDİLDİĞİNE" if ihl and mak else "A. İfade özgürlüğünün İHLAL EDİLDİĞİNE" if ihl
              else "A. Başvurunun KABUL EDİLEMEZ OLDUĞUNA" if i % 8 == 0 else "A. Hakkın İHLAL EDİLMEDİĞİNE")
        _ay.append({"id": f"a{i}", "esas_no": f"2018/{i}", "court": "Birinci Bölüm", "karar_tarihi": f"2020-01-{i % 28 + 1:02d}", "year": 2020,
                    "text": f"I. BAŞVURUNUN KONUSU\n\n{konu}\n\nII. BAŞVURU SÜRECİ\n\n2. Süreç.\n\nIII. OLAY VE OLGULAR\n\n3. {olay}\n\n"
                            f"IV. İNCELEME VE GEREKÇE\n\n4. Gerekçe.\n\nV. HÜKÜM\n\nAçıklanan gerekçelerle; {hk}, 1/1/2020 tarihinde OYBİRLİĞİYLE karar verildi."})
    os.makedirs(KOK + "/drive/hf_veri/data/aym_bb")
    pd.DataFrame(_ay).to_parquet(KOK + "/drive/hf_veri/data/aym_bb/train-00000-of-00001.parquet", row_group_size=20)

# ---- sahte modüller
g = types.ModuleType("google"); gc = types.ModuleType("google.colab")
dr = types.SimpleNamespace(mount=lambda p: print("[sahte] drive bağlandı"))
class UD:
    @staticmethod
    def get(k): raise KeyError("SecretNotFound")
gc.drive = dr; gc.userdata = UD
sys.modules.update({"google": g, "google.colab": gc})
import huggingface_hub as hh, gradio
class HfApi:
    def list_repo_files(self, repo, repo_type=None): return ["README.md", "data/yargitay/a_00000.parquet", "data/yargitay/a_00016.parquet", "data/emsal/x.parquet"]
hh.HfApi = HfApi
hh.hf_hub_download = lambda repo, f, repo_type=None: (print("[sahte] indirildi", f), hf_dosya)[1]
sys.modules["sentence_transformers"] = None   # Colab'da var; burada yok → yedek yol test edilir

nb = json.load(open(NB))
G = {"__name__": "__main__"}
for j, c in enumerate(nb["cells"]):
    if c["cell_type"] != "code": continue
    src = "".join(c["source"])
    if src.startswith("%%writefile"):
        ad, govde = src.split("\n", 1); open(ad.split()[1], "w").write(govde); continue
    src = src.replace('/content/drive/MyDrive/lexagent', KOK + "/drive")
    src = re.sub(r"subprocess\.check_call\(\[sys\.executable, \"-m\", \"pip\".*?\]\)", "pass", src, flags=re.S)
    if "demo.launch(" in src:
        src = "demo.launch(server_port=7861, prevent_thread_lock=True, share=False)"
    if SENARYO == "drive" and "VERI_YOLU = None" in src:
        # pilot hattının ürettiği gibi işlenmiş veri + YANLIŞ boyutlu gömme önbelleği koy
        exec(src.split("VERI_YOLU = None")[0], G)
        d = G["isle"](HAM.drop(columns=["source", "month"]))
        d.to_parquet(KOK + "/drive/pilot_islenmis_full.parquet")
        import hashlib
        ek = hashlib.md5(("intfloat/multilingual-e5-small" + "|".join(d["id"].astype(str))).encode()).hexdigest()[:10]
        np.save(KOK + f"/drive/emb_{ek}.npy", np.random.rand(len(d), 384).astype("float32"))
    print(f"\n===== HÜCRE {j} =====")
    exec(compile(src, f"hucre{j}", "exec"), G)
print("\nDrive içeriği:", sorted(os.listdir(KOK + "/drive")))

# ---- işleyicileri doğrudan sına
E = G
md_, tab, iz, idx = E["emsal_ara"](E["ORNEK_OLAY"], [], None, 5)
assert len(tab) == 5 and "Araştırmacı" in iz and "<details><summary>Yöntem notu</summary>" in md_ and "AUC" in md_, md_
print("emsal:", md_[:160].replace("\n", " ")); print(tab[["Künye", "Sonuç"]].to_string(index=False))
assert "9. Hukuk" in tab["Künye"].iloc[0], "ilk sonuç iş hukuku olmalı"
dt = E["karar_ac"](2, idx); assert "Yılmaz" not in dt and "[İSİM]" in dt, dt[:400]
assert "Önce bir arama" in E["karar_ac"](1, [])
m2, t2, _, _ = E["emsal_ara"]("kira bedeli ödenmedi tahliye", ["3. Hukuk Dairesi"], 2020, 5)
assert all("3. Hukuk" in k for k in t2["Künye"]) and all(int(k.split("K. ")[1][:4]) >= 2020 for k in t2["Künye"]), t2
sm, st, si = E["sozlesme_incele"](None, E["ORNEK_SOZLESME"])
print(st.to_string(index=False))
assert {"3", "5"} <= set(st["Madde"]) and "yetki" in sm.lower() or "Yetki" in sm, sm
import docx
dd = docx.Document(); [dd.add_paragraph(p) for p in E["ORNEK_SOZLESME"].split("\n")]; dd.save("s.docx")
assert "Madde 3" in E["sozlesme_incele"]("s.docx", "")[0]
open("bos.pdf", "wb").write(b"%PDF-1.4\n%%EOF")
print("bozuk pdf:", E["sozlesme_incele"]("bos.pdf", "")[0][:120])
ts, tu, ti, ty = E["taslak_yap"]("dava dilekçesi", "İstanbul 3. İş Mahkemesi", "A", "B", "Kıdem", E["ORNEK_OLAY"] + " 2099/77 sayılı karar", "Kabul", 3, False, "")
assert "2099/77" in tu and "EMSAL KARARLAR" in ts and os.path.exists(ty), tu
ts2, tu2, _, _ = E["taslak_yap"]("ihtarname", "", "A", "B", "Kira", "Kira ödenmedi", "Öde", 2, True, "gecersiz-anahtar")
assert "KEŞİDECİ" in ts2
print("taslak uyarı:", tu)
for girdi, beklenen in [(E["ORNEK_OLAY"], "EMSAL"), (E["ORNEK_SOZLESME"], "SÖZLEŞME"), ("Kira alacağı için kiracıya ihtarname taslağı hazırla", "TASLAK")]:
    a, b, c = E["koordinator"](girdi); assert beklenen in c, (beklenen, c)
print("koordinatör boş:", E["koordinator"]("")[0])

# ---- v2: mevzuat
if SENARYO == "drive":
    assert E["MEV"] is not None
    assert os.path.exists(KOK + "/drive/mevzuat/mevzuat_maddeler_v2.parquet"), "v2 tablosu üretilmedi"
    assert "bolucu_surum" in pd.read_parquet(KOK + "/drive/mevzuat/mevzuat_maddeler_v2.parquet").columns
    assert E["MEV"].getir("TBK", "344")["baslik"] == "Kira bedelinin belirlenmesi"
    m9, t9, _, i9 = E["emsal_ara"](E["ORNEK_OLAY"], [], None, 5)
    assert "✓ <b>HMK m. 297</b>" in m9, m9
    print("emsal madde bölümü:", m9[m9.index("Gösterilen"):][:300].replace("\n", " "))
    kd = E["karar_ac"](1, i9); assert "Atıf yapılan maddeler" in kd and "HMK m. 297" in kd, kd
    m3, _, _, _ = E["emsal_ara"]("taksirle yaralama mahkumiyet", ["12. Ceza Dairesi"], None, 5)
    assert "✓ <b>TCK m. 89</b>" in m3 and "⚠ **TCK 53**" in m3 and "madde veri setinde yok" in m3, m3
    mm, mt, mi, mx = E["mevzuat_ara"]("TBK 344", [], 10)
    assert "tüketici fiyat" in mm and "TBK m. 344" in mm and "CC-BY" in mm, mm
    mm, mt, mi, mx = E["mevzuat_ara"]("ceza koşulu indirim", ["TBK (6098)"], 5)
    assert mt["Madde"].iloc[0] == "TBK m. 182" and len(mx) == len(mt), mt
    assert "kendiliğinden indirir" in E["madde_ac"](1, mx)
    assert "mülga" in E["mevzuat_ara"]("BK 125", [], 5)[0]
    assert "TBK (6098)" in E["KANUN_SECENEK"] and "İK (4857)" in E["KANUN_SECENEK"], E["KANUN_SECENEK"]
    sm, st, _ = E["sozlesme_incele"](None, E["ORNEK_SOZLESME"])
    assert "📖" in sm and "TBK m. 182" in sm and "İlgili olabilecek hükümler" in st.columns, sm
    print(st[["Madde", "İlgili olabilecek hükümler"]].to_string(index=False))
    ts, tu, ti, _ = E["taslak_yap"]("dava dilekçesi", "İstanbul 3. İş Mahkemesi", "A", "B", "Kıdem", E["ORNEK_OLAY"] + " TBK 9999 ve 2099/77", "Kabul", 3, False, "")
    hn = ts.split("HUKUKİ NEDENLER:")[1].split("EMSAL KARARLAR:")[0]
    assert "HMK m. 297" in hn and "Hüküm, Türk Milleti adına" in hn, hn
    assert "TBK 9999" in tu and "2099/77" in tu, tu
    print("HUKUKİ NEDENLER:", hn.strip()[:300])
    a, b, c = E["koordinator"]("TBK 344"); assert "MEVZUAT" in c and "tüketici fiyat" in a, a
    # AYM
    assert E["AYM"] is not None and len(E["AYM"]) == 60 and os.path.exists(KOK + "/drive/aym_islenmis_v1.parquet")
    am_, at_, ai_, ax_ = E["aym_ara"](E["ORNEK_AYM"], "Tümü", 10)
    assert "Esasa girilen" in am_ and "tahmin değil" in am_ and len(at_) == 10 and all("makul" in h.lower() for h in at_["İhlal edilen hak"] if h != "—"), am_
    print("AYM dağılım:", am_[:300].replace("\n", " "))
    ad_ = E["aym_ac"](1, ax_); assert "KARAASLAN" not in ad_ and "Hüküm" in ad_, ad_
    assert "yeterli" in E["aym_ara"]("gazete makale", "İfade / basın", 10)[0].lower()
    # karma (BM25 + anlamsal) yolu: sahte kodlayıcıyla
    _enc = E["lx"].stub_encoder(64)
    E["enc_anlam"] = lambda q: _enc([q])[0]
    _gm = E["mz"].gomme_metinleri(E["MEV"].df)
    E["MEV"].anlamsal_bagla(np.vstack([_enc([x])[0] if x else np.zeros(64, dtype="float32") for x in _gm]), E["enc_anlam"])
    mm2 = E["mevzuat_ara"]("ceza koşulu indirim", [], 5)
    assert "TBK m. 182" in mm2[1]["Madde"].tolist(), mm2[1]
    print("anlamsal yol (mevzuat) GEÇTİ")
else:
    assert E["MEV"] is None
    assert "Mevzuat tablosu yüklenmedi" in E["mevzuat_ara"]("TBK 344", [], 5)[0]
    assert "Mevzuat tablosu yüklenmedi" in E["madde_ac"](1, [1])
    a, b, c = E["koordinator"]("TBK 344"); assert "MEVZUAT" in c and "yüklenmedi" in a
    assert E["AYM"] is None and "AYM bireysel başvuru verisi yüklenmedi" in E["aym_ara"]("x", "Tümü", 5)[0]
    assert "Atıf yapılan maddeler" not in E["karar_ac"](1, E["emsal_ara"](E["ORNEK_OLAY"], [], None, 5)[3])
    assert "mevzuat tablosu yüklenmedi" in E["sozlesme_incele"](None, E["ORNEK_SOZLESME"])[0]
print("\nHARNESS GEÇTİ:", SENARYO)
if len(sys.argv) > 3:
    import time; time.sleep(int(sys.argv[3]))
