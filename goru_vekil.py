"""YALNIZ DENEME DÜZENİ (teslimde yok): Hermes'in görüntü okuma çağrısını Flash-Lite'a götürür.

Çözen model görüntü alamadığı için vision_analyze isteği burada yerel Gemini API'sine
yüksek çözünürlükle gönderilir; dönen metin çözene gider. Her çağrının maliyeti
"MALIYET {...}" satırıyla yazılır; görev başına sınır aşılınca yeni çağrı yapılmaz.
Bu, teslim modelinin kendi görmesiyle AYNI ŞEY DEĞİLDİR.
"""
import base64
import io
import json
import os
import sys
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from goru_istem import KURAL, PARCA, parcalar_kutulari

MODEL = "gemini-3.1-flash-lite"  # başka model kabul edilmez (Halil, 23.12)
FIYAT = (0.25, 1.50)  # $ / 1M girdi, çıktı (düşünme dahil)
EN_COK_CIKTI = 8000
SINIR = float(os.environ.get("AJAN_GORU_SINIR_USD", "0.20"))
UPSTREAM = os.environ.get("AJAN_GORU_UPSTREAM", "https://generativelanguage.googleapis.com")
BUYUK = 2500  # piksel; bundan büyük pafta parçalara bölünür
kilit = threading.Lock()
harcanan = 0.0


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
    """Tek Flash-Lite çağrısı; sınır ve maliyet kaydı burada."""
    global harcanan
    if harcanan >= SINIR:
        raise RuntimeError("image reading budget for this task is used up")
    govde = {"contents": [{"role": "user", "parts": parts}],
             "generationConfig": {"maxOutputTokens": EN_COK_CIKTI,
                                  "mediaResolution": "MEDIA_RESOLUTION_HIGH"}}
    istek = urllib.request.Request(
        f"{UPSTREAM}/v1beta/models/{MODEL}:generateContent", data=json.dumps(govde).encode(),
        headers={"x-goog-api-key": os.environ["AJAN_GORU_ANAHTARI"], "Content-Type": "application/json"})
    with urllib.request.urlopen(istek, timeout=180) as y:
        d = json.load(y)
    u = d.get("usageMetadata", {})
    girdi = u.get("promptTokenCount", 0)
    cikti = u.get("candidatesTokenCount", 0) + u.get("thoughtsTokenCount", 0)
    usd = girdi / 1e6 * FIYAT[0] + cikti / 1e6 * FIYAT[1]
    harcanan += usd
    print("MALIYET " + json.dumps({"model": MODEL, "girdi": girdi, "cikti": cikti,
                                   "usd": round(usd, 6), "toplam": round(harcanan, 6)}),
          file=sys.stderr, flush=True)
    metin = "".join(p.get("text", "") for p in d["candidates"][0]["content"].get("parts", []))
    return metin, girdi, cikti


def bol(parca):
    """Büyük görüntüyü örtüşen parçalara ayırır; küçükse ya da kütüphane yoksa None."""
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(base64.b64decode(parca["inline_data"]["data"])))
        print(f"GORU-BOYUT {im.width}x{im.height}", file=sys.stderr, flush=True)
        if max(im.size) < BUYUK:
            return None
        im = im.convert("RGB")
        out = []
        for yer, kutu in parcalar_kutulari(*im.size):
            b = io.BytesIO()
            im.crop(kutu).save(b, "PNG")
            out.append((yer, {"inline_data": {"mime_type": "image/png", "data": base64.b64encode(b.getvalue()).decode()}}))
        return out
    except Exception as e:
        print(f"GORU-BOLUNEMEDI {type(e).__name__}", file=sys.stderr, flush=True)
        return None


def oku(messages):
    tum = list(parcalar(messages))
    soru = "\n".join(p["text"] for p in tum if "text" in p)
    resimler = [p for p in tum if "inline_data" in p]
    istem = KURAL + "\nThe engineer also asks:\n" + soru
    with kilit:  # sırayla: sınır tek çağrıyla aşılabilecek kadar küçük kalsın
        kesitler = bol(resimler[0]) if len(resimler) == 1 else None
        if not kesitler:
            return cagir([{"text": istem}] + resimler)
        metinler, girdi, cikti = [], 0, 0
        for yer, resim in kesitler:
            m, g, c = cagir([{"text": PARCA.format(yer=yer) + istem}, resim])
            metinler.append(f"## {yer}\n{m}")
            girdi, cikti = girdi + g, cikti + c
    return "\n\n".join(metinler), girdi, cikti


class Vekil(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def gonder(self, kod, tur, govde):
        self.send_response(kod)
        self.send_header("Content-Type", tur)
        self.send_header("Content-Length", str(len(govde)))
        self.end_headers()
        self.wfile.write(govde)

    def do_GET(self):
        self.gonder(200, "application/json", json.dumps({"data": [{"id": MODEL}]}).encode())

    def do_POST(self):
        try:
            v = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            metin, girdi, cikti = oku(v["messages"])
        except Exception as e:  # ayrıntıda anahtar yok: adres ve başlık yazılmaz
            print(f"GORU-HATA {type(e).__name__} {getattr(e, 'code', '')}", file=sys.stderr, flush=True)
            return self.gonder(400, "application/json", json.dumps({"error": {"message": f"image reading failed: {type(e).__name__}"}}).encode())
        ust = {"id": "goru", "created": 1, "model": MODEL}
        kullanim = {"prompt_tokens": girdi, "completion_tokens": cikti, "total_tokens": girdi + cikti}
        mesaj = {"role": "assistant", "content": metin}
        if v.get("stream"):
            p = [{**ust, "object": "chat.completion.chunk", "choices": [{"index": 0, "delta": mesaj, "finish_reason": None}]},
                 {**ust, "object": "chat.completion.chunk", "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}], "usage": kullanim}]
            return self.gonder(200, "text/event-stream", ("".join(f"data: {json.dumps(x)}\n\n" for x in p) + "data: [DONE]\n\n").encode())
        self.gonder(200, "application/json", json.dumps({**ust, "object": "chat.completion", "usage": kullanim,
                    "choices": [{"index": 0, "message": mesaj, "finish_reason": "stop"}]}).encode())


def tak(serve):
    """serve.py'nin Hermes ayarında yalnız görüntü yardımcısını bu vekile yöneltir."""
    if not os.environ.get("AJAN_GORU_ANAHTARI"):
        return
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Vekil)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    asil = serve["hermes_config"]

    def ayar(*a, **k):
        c = asil(*a, **k)
        c["auxiliary"]["vision"] = {"provider": "custom", "model": MODEL, "api_key": "vekil",
                                    "base_url": f"http://127.0.0.1:{srv.server_port}/v1", "timeout": 900}
        return c

    serve["hermes_config"] = ayar
    print("goru vekili acik", file=sys.stderr, flush=True)
