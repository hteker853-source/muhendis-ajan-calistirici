"""YALNIZ DENEME DÜZENİ (teslimde yok): Hermes'in görüntü okuma çağrısını Flash-Lite'a götürür.

Çözen model görüntü alamadığı için vision_analyze isteği burada yerel Gemini API'sine
yüksek çözünürlükle gönderilir; dönen metin çözene gider. Her çağrının maliyeti
"MALIYET {...}" satırıyla yazılır; görev başına sınır aşılınca yeni çağrı yapılmaz.
Bu, teslim modelinin kendi görmesiyle AYNI ŞEY DEĞİLDİR.
"""
import json
import os
import sys
import tempfile
import threading

import goru
import kasa

MODEL = "gemini-3.1-flash-lite"  # başka model kabul edilmez (Halil, 23.12)
EN_COK_CIKTI = 8000
SINIR = float(os.environ.get("AJAN_GORU_SINIR_USD", "0.10"))
UPSTREAM = os.environ.get("AJAN_GORU_UPSTREAM", "https://generativelanguage.googleapis.com")
kilit = threading.Lock()
KASA = kasa.Kasa(os.path.join(tempfile.mkdtemp(prefix="goru-kasa."), "kasa.json"), SINIR)


def parcalar(messages):
    for m in messages:
        icerik = m.get("content")
        if isinstance(icerik, str):
            yield {"text": icerik}
            continue
        for c in icerik or []:
            if c.get("type") == "text":
                yield {"text": c.get("text", "")}
            elif c.get("type") == "image_url":
                url = c["image_url"]["url"]
                bas, _, veri = url.partition(",")
                if not bas.startswith("data:"):
                    raise ValueError("yalnız gömülü görüntü")
                yield {"inline_data": {"mime_type": bas[5:].split(";")[0], "data": veri}}


def cagir(parts):
    """Tek Flash-Lite çağrısı; en yüksek maliyeti kasadan ayrılmadan gönderilmez."""
    govde = {"contents": [{"role": "user", "parts": parts}],
             "generationConfig": {"mediaResolution": "MEDIA_RESOLUTION_HIGH"}}
    kod, _, yanit, kayit = kasa.gonder(
        KASA, MODEL, f"{UPSTREAM}/v1beta/models/{MODEL}:generateContent",
        {"x-goog-api-key": os.environ["AJAN_GORU_ANAHTARI"]}, govde, EN_COK_CIKTI, zaman_asimi=180)
    print("MALIYET " + json.dumps(kayit), file=sys.stderr, flush=True)
    if kod != 200:
        raise RuntimeError(f"image service returned {kod}")
    d = json.loads(yanit)
    metin = "".join(p.get("text", "") for p in d["candidates"][0]["content"].get("parts", []))
    return metin, kayit.get("girdi", 0), kayit.get("cikti", 0)


class Okuyucu(goru.Reader):
    """Teslim kodunun okuma düzeni (goru.py); yalnız model çağrısı Flash-Lite'a gider."""

    def ask(self, body):
        with kilit:  # sırayla: sınır tek çağrıyla aşılabilecek kadar küçük kalsın
            metin, girdi, cikti = cagir(list(parcalar(body["messages"])))
        return metin, {"prompt_tokens": girdi, "completion_tokens": cikti, "total_tokens": girdi + cikti}

    def send(self, body):  # çözücü görüntü göremez: başarısız okumanın yedeği yok
        return 429, "application/json", b"{}"


def tak(serve):
    """serve.py'nin Hermes ayarında yalnız görüntü yardımcısını bu vekile yöneltir."""
    if not os.environ.get("AJAN_GORU_ANAHTARI"):
        return
    port = goru.serve_reader("", "", Okuyucu("http://kullanilmaz", ""))
    asil = serve["hermes_config"]

    def ayar(*a, **k):
        c = asil(*a, **k)
        c["auxiliary"]["vision"] = {"provider": "custom", "model": MODEL, "api_key": "vekil",
                                    "base_url": f"http://127.0.0.1:{port}/v1", "timeout": 900}
        return c

    serve["hermes_config"] = ayar
    print("goru vekili acik", file=sys.stderr, flush=True)
