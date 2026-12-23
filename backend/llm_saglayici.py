"""llm_saglayici.py - EmsalAI tek LLM katmanı: Gemini, Groq (ücretsiz katman), Ollama (yerel/ücretsiz), Grok (xAI), OpenAI, Anthropic ve yedek mod.

Ajanlar yalnızca `uret()` ya da `json_uret()` çağırır; hangi sağlayıcının kullanıldığını bilmez.
Ek bağımlılık yok (yalnızca standart kütüphane). Anahtarlar kod içine gömülmez; ortam değişkenlerinden
veya varsa yerel `.env` dosyasından okunur:

  LLM_SAGLAYICI    otomatik (varsayılan) | gemini | groq | ollama | grok | openai | anthropic | yok
  GEMINI_API_KEY,  GEMINI_MODEL      (varsayılan model: gemini-2.5-flash — AI Studio ücretsiz katmanı var)
  GROQ_API_KEY,    GROQ_MODEL        (varsayılan model: openai/gpt-oss-20b — Groq ücretsiz katmanı var)
  OLLAMA_MODEL,    OLLAMA_HOST       (yerel, API anahtarsız/ücretsiz; varsayılan adres: http://127.0.0.1:11434)
  XAI_API_KEY,     GROK_MODEL        (varsayılan model: grok-3-mini)
  OPENAI_API_KEY,  OPENAI_MODEL      (varsayılan model: gpt-4o-mini; isteğe bağlı OPENAI_BASE_URL)
  ANTHROPIC_API_KEY, ANTHROPIC_MODEL (varsayılan model: claude-sonnet-4-20250514)
  LLM_ZAMAN_ASIMI  saniye, varsayılan 60

Sıra 'otomatik' modda: gemini -> groq -> ollama (yalnızca OLLAMA_MODEL/HOST tanımlıysa) -> grok -> openai -> anthropic.
Hata (429 limit, 5xx, ağ, bozuk yanıt) olursa sıradakine geçilir. Hiçbiri yoksa LLMYok fırlatılır;
çağıran taraf bunu yakalayıp şablonlu yedek rapora düşmelidir.
"""
import json
import os
import re
import time
import urllib.error
import urllib.request

VARSAYILAN_MODELLER = {
    "gemini": "gemini-2.5-flash",
    "groq": "openai/gpt-oss-20b",
    "ollama": "qwen2.5:3b",
    "grok": "grok-3-mini",
    "openai": "gpt-4o-mini",
    "anthropic": "claude-sonnet-4-20250514",
}

_ANAHTAR_DEGISKENLERI = {
    "gemini": ("GEMINI_API_KEY",),
    "groq": ("GROQ_API_KEY",),
    "grok": ("XAI_API_KEY", "GROK_API_KEY"),
    "openai": ("OPENAI_API_KEY",),
    "anthropic": ("ANTHROPIC_API_KEY",),
}

_MODEL_DEGISKENLERI = {
    "gemini": "GEMINI_MODEL",
    "groq": "GROQ_MODEL",
    "ollama": "OLLAMA_MODEL",
    "grok": "GROK_MODEL",
    "openai": "OPENAI_MODEL",
    "anthropic": "ANTHROPIC_MODEL",
}


class LLMHata(Exception):
    """Tek bir sağlayıcı çağrısı başarısız oldu."""


class LLMYok(Exception):
    """Kullanılabilir sağlayıcı yok ya da hepsi başarısız oldu; yedek moda geçilmeli."""


def _varsayilan_env_yolu():
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")


def env_yukle(yol=None, ustune_yaz=False):
    """Yerel .env dosyasındaki KEY=VALUE satırlarını os.environ'a yükler. Dosya yoksa sessizce döner."""
    hedef = yol or _varsayilan_env_yolu()
    if not os.path.isfile(hedef):
        return False
    with open(hedef, "r", encoding="utf-8") as f:
        for ham in f:
            satir = ham.strip()
            if not satir or satir.startswith("#") or "=" not in satir:
                continue
            if satir.startswith("export "):
                satir = satir[7:].strip()
            k, v = satir.split("=", 1)
            k = k.strip()
            v = v.strip()
            if len(v) >= 2 and v[0] == v[-1] and v[0] in ('"', "'"):
                v = v[1:-1]
            if k and (ustune_yaz or k not in os.environ or not os.environ.get(k)):
                os.environ[k] = v
    return True


def env_kaydet(degerler, yol=None):
    """Verilen sözlükteki anahtar/değerleri .env dosyasına güvenli biçimde yazar (mevcut diğer satırları korur)."""
    hedef = yol or _varsayilan_env_yolu()
    satirlar = []
    if os.path.isfile(hedef):
        with open(hedef, "r", encoding="utf-8") as f:
            satirlar = f.read().splitlines()
    guncel = {k: str(v).strip() for k, v in degerler.items() if k}
    yazilan = set()
    yeni_satirlar = []
    for ham in satirlar:
        s = ham.strip()
        if s and not s.startswith("#") and "=" in s:
            k = s.split("=", 1)[0].strip()
            if k in guncel:
                yazilan.add(k)
                if guncel[k]:
                    yeni_satirlar.append(f"{k}={guncel[k]}")
                continue
        yeni_satirlar.append(ham)
    for k, v in guncel.items():
        if k not in yazilan and v:
            yeni_satirlar.append(f"{k}={v}")
    with open(hedef, "w", encoding="utf-8") as f:
        f.write("\n".join(yeni_satirlar) + ("\n" if yeni_satirlar else ""))
    return hedef


def _http_post(url, basliklar, govde, zaman_asimi):
    tam_basliklar = {"User-Agent": "EmsalAI/1.0", **basliklar}
    istek = urllib.request.Request(url, data=json.dumps(govde).encode("utf-8"), headers=tam_basliklar, method="POST")
    try:
        with urllib.request.urlopen(istek, timeout=zaman_asimi) as y:
            return y.status, json.loads(y.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            ic = json.loads(e.read().decode("utf-8"))
        except Exception:
            ic = {}
        return e.code, ic
    except Exception as e:  # ağ, zaman aşımı, bozuk JSON
        raise LLMHata(f"ağ hatası: {type(e).__name__}") from None


def _hata_ozeti(ad, kod, y):
    mesaj = ""
    if isinstance(y, dict):
        err = y.get("error")
        if isinstance(err, dict):
            mesaj = str(err.get("message") or err.get("status") or "")
        elif isinstance(err, str):
            mesaj = err
        elif y.get("message"):
            mesaj = str(y.get("message"))
    mesaj = re.sub(r"\s+", " ", mesaj).strip()[:140]
    return f"{ad} HTTP {kod}" + (f" ({mesaj})" if mesaj else "")


HTTP = _http_post   # testte sahte bir işlevle değiştirilir


def _zaman_asimi():
    try:
        return float(os.environ.get("LLM_ZAMAN_ASIMI", 60))
    except ValueError:
        return 60.0


def _anahtar_al(ad):
    if ad == "ollama":
        # Yerel Ollama anahtar istemez; ancak kullanıcı açıkça OLLAMA_MODEL/OLLAMA_HOST veya LLM_SAGLAYICI=ollama seçtiyse aktiftir
        secim = (os.environ.get("LLM_SAGLAYICI") or "").strip().lower()
        if secim == "ollama" or os.environ.get("OLLAMA_MODEL", "").strip() or os.environ.get("OLLAMA_HOST", "").strip():
            return "yerel"
        return ""
    for deg in _ANAHTAR_DEGISKENLERI.get(ad, ()):
        val = (os.environ.get(deg) or "").strip()
        if val:
            return val
    return ""


def _model_al(ad):
    deg = _MODEL_DEGISKENLERI.get(ad, "")
    val = (os.environ.get(deg) or "").strip() if deg else ""
    return val or VARSAYILAN_MODELLER.get(ad, "")


def _gemini(sistem, istem, json_mod):
    anahtar, model = _anahtar_al("gemini"), _model_al("gemini")
    if not anahtar or not model:
        raise LLMHata("GEMINI_API_KEY tanımlı değil")
    govde = {"contents": [{"role": "user", "parts": [{"text": istem}]}],
             "generationConfig": {"temperature": 0.2}}
    if sistem:
        govde["systemInstruction"] = {"parts": [{"text": sistem}]}
    if json_mod:
        govde["generationConfig"]["responseMimeType"] = "application/json"
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    kod, y = HTTP(url, {"Content-Type": "application/json", "x-goog-api-key": anahtar}, govde, _zaman_asimi())
    if kod != 200:
        raise LLMHata(_hata_ozeti("gemini", kod, y))
    try:
        return "".join(p.get("text", "") for p in y["candidates"][0]["content"]["parts"]).strip()
    except (KeyError, IndexError, TypeError):
        raise LLMHata("gemini yanıtı beklenen biçimde değil") from None


GROQ_YEDEK_MODELLER = ["openai/gpt-oss-20b", "qwen/qwen3.8-27b", "openai/gpt-oss-120b"]


def _groq(sistem, istem, json_mod):
    anahtar = _anahtar_al("groq")
    if not anahtar:
        raise LLMHata("GROQ_API_KEY tanımlı değil")
    secili = (os.environ.get("GROQ_MODEL") or "").strip()
    modeller = [secili] + [m for m in GROQ_YEDEK_MODELLER if m != secili] if secili else list(GROQ_YEDEK_MODELLER)
    # Testlerde özel HTTP işlevi tek model bekleyebilir; 429 dışında ilk hatada dur, 429'da sıradaki Groq modeline geç
    mesajlar = ([{"role": "system", "content": sistem}] if sistem else []) + [{"role": "user", "content": istem}]
    son_hata = "GROQ_MODEL tanımlı değil"
    for model in modeller:
        govde = {"model": model, "messages": mesajlar, "temperature": 0.2}
        if json_mod:
            govde["response_format"] = {"type": "json_object"}
        kod, y = HTTP("https://api.groq.com/openai/v1/chat/completions",
                      {"Content-Type": "application/json", "Authorization": f"Bearer {anahtar}"}, govde, _zaman_asimi())
        if kod == 200:
            try:
                return y["choices"][0]["message"]["content"].strip()
            except (KeyError, IndexError, TypeError):
                raise LLMHata("groq yanıtı beklenen biçimde değil") from None
        son_hata = _hata_ozeti("groq", kod, y)
        if kod != 429:
            raise LLMHata(son_hata)
    raise LLMHata(son_hata)


def _ollama(sistem, istem, json_mod):
    if not _anahtar_al("ollama"):
        raise LLMHata("OLLAMA_MODEL tanımlı değil")
    model = _model_al("ollama")
    host = (os.environ.get("OLLAMA_HOST") or "http://127.0.0.1:11434").rstrip("/")
    mesajlar = ([{"role": "system", "content": sistem}] if sistem else []) + [{"role": "user", "content": istem}]
    govde = {"model": model, "messages": mesajlar, "stream": False, "options": {"temperature": 0.2}}
    if json_mod:
        govde["format"] = "json"
    kod, y = HTTP(f"{host}/api/chat", {"Content-Type": "application/json"}, govde, _zaman_asimi())
    if kod != 200:
        raise LLMHata(_hata_ozeti("ollama", kod, y))
    try:
        return y["message"]["content"].strip()
    except (KeyError, TypeError):
        raise LLMHata("ollama yanıtı beklenen biçimde değil") from None


def _grok(sistem, istem, json_mod):
    anahtar, model = _anahtar_al("grok"), _model_al("grok")
    if not anahtar or not model:
        raise LLMHata("XAI_API_KEY tanımlı değil")
    mesajlar = ([{"role": "system", "content": sistem}] if sistem else []) + [{"role": "user", "content": istem}]
    govde = {"model": model, "messages": mesajlar, "temperature": 0.2}
    if json_mod:
        govde["response_format"] = {"type": "json_object"}
    kod, y = HTTP("https://api.x.ai/v1/chat/completions",
                  {"Content-Type": "application/json", "Authorization": f"Bearer {anahtar}"}, govde, _zaman_asimi())
    if kod != 200:
        raise LLMHata(_hata_ozeti("grok", kod, y))
    try:
        return y["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError, TypeError):
        raise LLMHata("grok yanıtı beklenen biçimde değil") from None


def _openai(sistem, istem, json_mod):
    anahtar, model = _anahtar_al("openai"), _model_al("openai")
    if not anahtar or not model:
        raise LLMHata("OPENAI_API_KEY tanımlı değil")
    base = (os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
    mesajlar = ([{"role": "system", "content": sistem}] if sistem else []) + [{"role": "user", "content": istem}]
    govde = {"model": model, "messages": mesajlar, "temperature": 0.2}
    if json_mod:
        govde["response_format"] = {"type": "json_object"}
    kod, y = HTTP(f"{base}/chat/completions",
                  {"Content-Type": "application/json", "Authorization": f"Bearer {anahtar}"}, govde, _zaman_asimi())
    if kod != 200:
        raise LLMHata(_hata_ozeti("openai", kod, y))
    try:
        return y["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError, TypeError):
        raise LLMHata("openai yanıtı beklenen biçimde değil") from None


def _anthropic(sistem, istem, json_mod):
    anahtar, model = _anahtar_al("anthropic"), _model_al("anthropic")
    if not anahtar or not model:
        raise LLMHata("ANTHROPIC_API_KEY tanımlı değil")
    govde = {
        "model": model,
        "max_tokens": 2048,
        "temperature": 0.2,
        "messages": [{"role": "user", "content": istem}],
    }
    if sistem:
        govde["system"] = sistem
    kod, y = HTTP("https://api.anthropic.com/v1/messages",
                  {"Content-Type": "application/json", "x-api-key": anahtar, "anthropic-version": "2023-06-01"},
                  govde, _zaman_asimi())
    if kod != 200:
        raise LLMHata(_hata_ozeti("anthropic", kod, y))
    try:
        return "".join(p.get("text", "") for p in y["content"] if p.get("type") == "text").strip()
    except (KeyError, IndexError, TypeError):
        raise LLMHata("anthropic yanıtı beklenen biçimde değil") from None


SAGLAYICILAR = {"gemini": _gemini, "groq": _groq, "ollama": _ollama, "grok": _grok, "openai": _openai, "anthropic": _anthropic}


def sira():
    secim = os.environ.get("LLM_SAGLAYICI", "otomatik").strip().lower()
    if secim in ("yok", "kapali", "kapalı"):
        return []
    if secim in SAGLAYICILAR:
        return [secim]
    return ["gemini", "groq", "ollama", "grok", "openai", "anthropic"]


def hazir_saglayicilar():
    """Sırada bulunan ve anahtarı/yapılandırması hazır olan [(ad, model), ...] listesini döndürür."""
    return [(ad, _model_al(ad)) for ad in sira() if _anahtar_al(ad)]


def baglanti_testi():
    """Yapılandırılmış her sağlayıcıya kısa bir test isteği atar ve Markdown rapor döndürür (anahtar sızdırmaz)."""
    hazir = hazir_saglayicilar()
    if not hazir:
        return "⚠ Test edilecek API anahtarı/yerel model tanımlı değil."
    satirlar = []
    for ad, model in hazir:
        try:
            yanit = SAGLAYICILAR[ad]("", "Yalnızca OK yaz.", False)
            satirlar.append(f"- ✓ **{ad}** (`{model}`): Bağlantı başarılı (`{yanit[:30]}`).")
        except LLMHata as e:
            ipucu = ""
            if ad == "gemini" and ("403" in str(e) or "PERMISSION_DENIED" in str(e)):
                ipucu = " — Not: Yeni `AQ.` anahtarları da geçerlidir ancak bağlı Google Cloud projesinde 'Generative Language API' etkin olmalı, okul/iş hesabı kısıtı veya VPN olmamalıdır."
            elif ad == "groq" and "401" in str(e):
                ipucu = " — Not: `console.groq.com/keys` üzerinden geçerli bir `gsk_...` anahtarı oluşturun."
            satirlar.append(f"- ✗ **{ad}** (`{model}`): {e}{ipucu}")
    return "\n".join(satirlar)


def durum_ozeti():
    """Arayüzde anahtar sızdırmadan gösterilecek durum bilgisini döndürür."""
    secim = os.environ.get("LLM_SAGLAYICI", "otomatik").strip().lower()
    if secim in ("yok", "kapali", "kapalı"):
        return "**Dil modeli:** kapalı (`LLM_SAGLAYICI=yok`), yedek mod: kural tabanlı analiz, alıntı özetleri ve şablon rapor."
    hazir = hazir_saglayicilar()
    if hazir:
        liste = ", ".join(f"{ad} (`{model}`)" for ad, model in hazir)
        return f"**Dil modeli:** hazır ({liste}). Sağlayıcı hata verirse sıradakine geçilir."
    return "**Dil modeli:** anahtar tanımlı değil, yedek mod: kural tabanlı analiz, karar metninden alıntı özetleri ve şablon rapor."


def ayar_uygula(saglayici="otomatik", gemini_key="", gemini_model="", groq_key="", groq_model="",
                ollama_model="", ollama_host="", grok_key="", grok_model="",
                openai_key="", openai_model="", anthropic_key="", anthropic_model="",
                kaydet=False, env_yolu=None):
    """Arayüzden girilen API anahtarlarını ve model tercihlerini oturum ortamına (isteğe bağlı .env'e) uygular."""
    secim = (saglayici or "otomatik").strip().lower()
    os.environ["LLM_SAGLAYICI"] = secim
    degisimler = {"LLM_SAGLAYICI": secim}
    alanlar = [
        ("GEMINI_API_KEY", gemini_key),
        ("GEMINI_MODEL", gemini_model),
        ("GROQ_API_KEY", groq_key),
        ("GROQ_MODEL", groq_model),
        ("OLLAMA_MODEL", ollama_model),
        ("OLLAMA_HOST", ollama_host),
        ("XAI_API_KEY", grok_key),
        ("GROK_MODEL", grok_model),
        ("OPENAI_API_KEY", openai_key),
        ("OPENAI_MODEL", openai_model),
        ("ANTHROPIC_API_KEY", anthropic_key),
        ("ANTHROPIC_MODEL", anthropic_model),
    ]
    for deg, val in alanlar:
        temiz = (val or "").strip()
        if temiz:
            os.environ[deg] = temiz
            degisimler[deg] = temiz
    if kaydet:
        env_kaydet(degisimler, yol=env_yolu)
    return durum_ozeti()


def uret(istem, sistem="", json_mod=False):
    """Döner: (metin, saglayici_adi). Hiçbiri çalışmazsa LLMYok."""
    hatalar = []
    siradaki = sira()
    tek_saglayici = len(siradaki) == 1
    for ad in siradaki:
        deneme_sayisi = 3 if tek_saglayici else 2
        for deneme in range(deneme_sayisi):
            try:
                m = SAGLAYICILAR[ad](sistem, istem, json_mod)
                if m:
                    return m, ad
                raise LLMHata(f"{ad} boş yanıt")
            except LLMHata as e:
                hatalar.append(str(e))
                if "tanımlı değil" in str(e):
                    break                            # anahtar yok: yeniden denemenin anlamı yok
                if deneme < deneme_sayisi - 1:
                    bekle = (5.0 * (deneme + 1)) if ("HTTP 429" in str(e) and tek_saglayici) else 1.0
                    time.sleep(bekle)
    raise LLMYok("; ".join(hatalar) or "LLM kapalı")


def _json_ayikla(metin):
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", metin.strip(), flags=re.I)
    try:
        return json.loads(t)
    except ValueError:
        i, j = t.find("{"), t.rfind("}")
        if i >= 0 and j > i:
            return json.loads(t[i:j + 1])
        raise


def json_uret(istem, sistem="", gerekli_anahtarlar=()):
    """Geçerli JSON nesnesi döndürür; bozuksa bir kez daha ister. Döner: (dict, saglayici_adi)."""
    ek = "\n\nYalnızca geçerli bir JSON nesnesi döndür; açıklama ya da kod bloğu ekleme."
    son = None
    for _ in range(2):
        metin, ad = uret(istem + ek, sistem, json_mod=True)
        try:
            d = _json_ayikla(metin)
            if isinstance(d, dict) and all(k in d for k in gerekli_anahtarlar):
                return d, ad
            son = "gerekli anahtarlar eksik"
        except ValueError:
            son = "JSON ayrıştırılamadı"
        ek = f"\n\nÖnceki yanıtın geçersizdi ({son}). Yalnızca geçerli bir JSON nesnesi döndür."
    raise LLMYok(son)


env_yukle()


# ============================ Kendi kendini test (ağ gerekmez) ============================
def selftest(verbose=True):
    global HTTP
    import tempfile
    eski_http, eski_env = HTTP, dict(os.environ)
    ok = []

    def t(ad, kosul):
        ok.append(bool(kosul))
        if verbose:
            print(("OK  " if kosul else "HATA"), ad)

    def temiz():
        for k in ("GEMINI_API_KEY", "GEMINI_MODEL", "GROQ_API_KEY", "GROQ_MODEL", "OLLAMA_MODEL", "OLLAMA_HOST",
                  "XAI_API_KEY", "GROK_API_KEY", "GROK_MODEL",
                  "OPENAI_API_KEY", "OPENAI_MODEL", "OPENAI_BASE_URL", "ANTHROPIC_API_KEY", "ANTHROPIC_MODEL", "LLM_SAGLAYICI"):
            os.environ.pop(k, None)
    try:
        temiz()
        try:
            uret("x"); t("anahtarsız: LLMYok", False)
        except LLMYok:
            t("anahtarsız: LLMYok", True)

        os.environ.update(GEMINI_API_KEY="g", XAI_API_KEY="x")
        t("varsayılan model adı kullanılır", _model_al("gemini") == VARSAYILAN_MODELLER["gemini"] and _model_al("grok") == VARSAYILAN_MODELLER["grok"])

        cagrilar = []

        def sahte(url, bas, govde, zt):
            cagrilar.append(url)
            if "generativelanguage" in url:
                return 429, {}
            return 200, {"choices": [{"message": {"content": "{\"alan\": \"is\"}"}}]}
        HTTP = sahte
        time_sleep, globals()["time"].sleep = time.sleep, lambda s: None
        m, ad = uret("x")
        t("gemini 429 -> grok'a geçer", ad == "grok" and any("x.ai" in u for u in cagrilar))
        d, ad = json_uret("x", gerekli_anahtarlar=("alan",))
        t("json_uret", d == {"alan": "is"})

        os.environ["LLM_SAGLAYICI"] = "yok"
        try:
            uret("x"); t("LLM_SAGLAYICI=yok", False)
        except LLMYok:
            t("LLM_SAGLAYICI=yok", True)
        os.environ["LLM_SAGLAYICI"] = "gemini"

        def gem_ok(url, bas, govde, zt):
            return 200, {"candidates": [{"content": {"parts": [{"text": "```json\n{\"a\": 1}\n```"}]}}]}
        HTTP = gem_ok
        d, ad = json_uret("x")
        t("gemini + kod bloğu temizleme", d == {"a": 1} and ad == "gemini")

        os.environ.update(GROQ_API_KEY="gq", LLM_SAGLAYICI="groq")
        HTTP = lambda url, bas, govde, zt: (200, {"choices": [{"message": {"content": "{\"gq\": 1}"}}]})
        d, ad = json_uret("x", gerekli_anahtarlar=("gq",))
        t("groq JSON desteği", d == {"gq": 1} and ad == "groq")

        temiz()
        os.environ.update(OLLAMA_MODEL="qwen2.5:3b", LLM_SAGLAYICI="ollama")
        HTTP = lambda url, bas, govde, zt: (200, {"message": {"content": "{\"yerel\": true}"}})
        d, ad = json_uret("x", gerekli_anahtarlar=("yerel",))
        t("ollama yerel JSON desteği", d == {"yerel": True} and ad == "ollama")

        os.environ.update(OPENAI_API_KEY="ok", LLM_SAGLAYICI="openai")
        HTTP = lambda url, bas, govde, zt: (200, {"choices": [{"message": {"content": "{\"ok\": true}"}}]})
        d, ad = json_uret("x", gerekli_anahtarlar=("ok",))
        t("openai JSON desteği", d == {"ok": True} and ad == "openai")

        os.environ.update(ANTHROPIC_API_KEY="ak", LLM_SAGLAYICI="anthropic")
        HTTP = lambda url, bas, govde, zt: (200, {"content": [{"type": "text", "text": "{\"ak\": 1}"}]})
        d, ad = json_uret("x", gerekli_anahtarlar=("ak",))
        t("anthropic JSON desteği", d == {"ak": 1} and ad == "anthropic")

        with tempfile.TemporaryDirectory() as td:
            ep = os.path.join(td, ".env")
            temiz()
            ozet = ayar_uygula(saglayici="gemini", gemini_key="gizli-test", kaydet=True, env_yolu=ep)
            t("ayar_uygula durumu günceller ve anahtar sızdırmaz", "gemini" in ozet and "gizli-test" not in ozet)
            HTTP = lambda url, bas, govde, zt: (403, {"error": {"message": "Permission denied on the service."}})
            rapor_test = baglanti_testi()
            t("baglanti_testi hata ayrıntısını gösterir", "Permission denied" in rapor_test and "Generative Language API" in rapor_test)
            temiz()
            env_yukle(ep)
            t(".env okuma ve yazma", os.environ.get("GEMINI_API_KEY") == "gizli-test" and os.environ.get("LLM_SAGLAYICI") == "gemini")

        globals()["time"].sleep = time_sleep
    finally:
        HTTP = eski_http
        os.environ.clear(); os.environ.update(eski_env)
    assert all(ok), "llm_saglayici selftest başarısız"
    return True


if __name__ == "__main__":
    selftest()
