"""Ücretli Google çağrılarının TEK geçiş yeri.

Her çağrı gönderilmeden önce en yüksek olası maliyeti dosya kilidi altında ayrılır;
harcanan + açık ayırmalar + yeni ayırma tavanı aşıyorsa istek HİÇ gönderilmez.
Yanıt gelince ayırma gerçek maliyetle kapatılır. Faturalanıp faturalanmadığı
bilinmeyen durumda (zaman aşımı, 5xx, kullanım bilgisi yok) ayrılan tutar harcanmış sayılır.
"""
import copy
import fcntl
import json
import uuid
import urllib.error
import urllib.request

# $ / 1M jeton: girdi, çıktı (düşünme dahil). KAYNAK: resmî fiyat sayfası, 23.12.
FIYATLAR = {"gemini-3.1-flash-lite": (0.25, 1.50), "gemini-4-neon": (3.00, 15.00)}
ONBELLEK = {"gemini-3.1-flash-lite": 0.025, "gemini-4-neon": 0.15}  # önbellekten okunan girdi
RESIM_JETONU = 2240  # resmî en yüksek değer (ultra_high); high = 1120
PAY_JETONU = 1000    # biçim ekleri için


class Yetersiz(RuntimeError):
    """Tavan izin vermiyor; istek gönderilmedi."""


class Kasa:
    def __init__(self, yol, tavan):
        self.yol, self.tavan = str(yol), float(tavan)

    def _islem(self, fn):
        with open(self.yol, "a+") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            f.seek(0)
            d = json.loads(f.read() or '{"harcanan": 0.0, "acik": {}, "asim": false}')
            sonuc = fn(d)
            f.seek(0)
            f.truncate()
            f.write(json.dumps(d))
            f.flush()
            return sonuc

    def durum(self):
        return self._islem(lambda d: copy.deepcopy(d))

    def ayir(self, usd):
        def fn(d):
            bagli = d["harcanan"] + sum(d["acik"].values())
            if d["asim"] or bagli + usd > self.tavan:
                raise Yetersiz(f"budget: committed {bagli:.4f} + next call up to {usd:.4f} > cap {self.tavan:.2f} USD")
            kimlik = uuid.uuid4().hex
            d["acik"][kimlik] = usd
            return kimlik
        return self._islem(fn)

    def kapat(self, kimlik, gercek=None):
        """gercek None ise ayrılan aynen harcanmış sayılır; 0 ise faturalanmamıştır."""
        def fn(d):
            ayrilan = d["acik"].pop(kimlik)
            usd = ayrilan if gercek is None else gercek
            d["harcanan"] += usd
            if usd > ayrilan + 1e-9:  # tahmin yanlışmış: başka çağrı yapılmaz
                d["asim"] = True
            return usd
        return self._islem(fn)


def _resim_ayikla(x, sayac):
    """Gömülü görüntü verisini metin boyutu hesabından çıkarır, sayısını tutar."""
    if isinstance(x, dict):
        if "inline_data" in x:
            sayac[0] += 1
            return {}
        if x.get("type") == "image_url":
            sayac[0] += 1
            return {}
        return {k: _resim_ayikla(v, sayac) for k, v in x.items()}
    if isinstance(x, list):
        return [_resim_ayikla(v, sayac) for v in x]
    if isinstance(x, str) and x.startswith("data:image/"):
        sayac[0] += 1
        return ""
    return x


def _jeton_ust(x):
    """Bir jeton en az bir bayttır, görüntü en çok RESIM_JETONU'dur."""
    resim = [0]
    metin = json.dumps(_resim_ayikla(x, resim), ensure_ascii=False).encode("utf-8", "replace")
    return len(metin) + resim[0] * RESIM_JETONU


class Uzayan:
    """Uzayan konuşmada daha dar ama yine kesin sınır: bir önceki isteğin FATURALANAN girdisi
    ile yalnız sona eklenen mesajların baytı. Ön ek aynen tutmuyorsa kullanılmaz."""

    def __init__(self):
        self.son = []  # (mesaj dışı alanlar, mesajlar, faturalanan girdi)

    @staticmethod
    def _ayir(govde):
        sabit = json.dumps({k: v for k, v in govde.items() if k in ("model", "tools")}, sort_keys=True)
        return sabit, [json.dumps(m, sort_keys=True) for m in govde.get("messages", [])]

    def ust(self, govde):
        sabit, mesajlar = self._ayir(govde)
        uyan = [(len(m), g) for s, m, g in self.son if s == sabit and mesajlar[:len(m)] == m]
        if not uyan:
            return None
        n, girdi = max(uyan)
        return girdi + _jeton_ust(govde["messages"][n:]) + PAY_JETONU

    def kaydet(self, govde, girdi):
        self.son.append((*self._ayir(govde), girdi))


def en_cok_usd(model, govde, cikti_tavani, girdi_ust=None):
    girdi = _jeton_ust(govde) + PAY_JETONU
    if girdi_ust is not None:
        girdi = min(girdi, girdi_ust)
    fg, fc = FIYATLAR[model]
    return (girdi * fg + cikti_tavani * fc) / 1e6


def _kullanim(metin):
    """(girdi, çıktı+düşünme, önbellekten) ya da None. Yerel generateContent ve OpenAI uyumlu (SSE dahil)."""
    try:
        satirlar = [x[6:] for x in metin.splitlines() if x.startswith("data: ") and x != "data: [DONE]"]
        olaylar = [json.loads(x) for x in satirlar] if satirlar else [json.loads(metin)]
        for o in reversed(olaylar):
            u = o.get("usageMetadata")
            if u and "promptTokenCount" in u:
                g = u["promptTokenCount"]
                c = max(u.get("candidatesTokenCount", 0) + u.get("thoughtsTokenCount", 0), u.get("totalTokenCount", g) - g)
                return g, c, min(g, u.get("cachedContentTokenCount") or 0)
            u = o.get("usage")
            if u and "prompt_tokens" in u:
                g = u["prompt_tokens"]
                c = max(u.get("completion_tokens", 0), u.get("total_tokens", g) - g)
                return g, c, min(g, (u.get("prompt_tokens_details") or {}).get("cached_tokens") or 0)
    except (ValueError, TypeError, AttributeError):
        pass
    return None


def gonder(kasa, model, url, basliklar, govde, cikti_tavani, zaman_asimi=400, kaydet=None, uzayan=None):
    """Ayır -> gönder -> kapat. Dönen: (http_kodu, içerik_turu, yanıt_bayt, kayıt).

    Çıktı tavanı burada gövdeye yazılır; çağıran unutamaz. Yetersiz bütçede Yetersiz yükselir.
    """
    govde = copy.deepcopy(govde)
    if "contents" in govde:
        ayar = govde.setdefault("generationConfig", {})
        ayar["maxOutputTokens"] = cikti_tavani
        ayar.pop("candidateCount", None)
    else:
        for k in ("max_completion_tokens", "n"):
            govde.pop(k, None)
        govde["max_tokens"] = cikti_tavani
    ayrilan = en_cok_usd(model, govde, cikti_tavani, uzayan.ust(govde) if uzayan else None)
    kimlik = kasa.ayir(ayrilan)
    istek = urllib.request.Request(url, data=json.dumps(govde).encode(),
                                   headers={**basliklar, "Content-Type": "application/json"})
    kayit = {"model": model, "ayrilan": round(ayrilan, 6)}
    gercek = None
    try:
        try:
            with urllib.request.urlopen(istek, timeout=zaman_asimi) as y:
                kod, tur, yanit = y.status, y.headers.get("Content-Type"), y.read()
        except urllib.error.HTTPError as e:
            kod, tur, yanit = e.code, "application/json", e.read()
        if kod == 200:
            u = _kullanim(yanit.decode("utf-8", "replace"))
            if u:
                fg, fc = FIYATLAR[model]
                gercek = ((u[0] - u[2]) * fg + u[2] * ONBELLEK[model] + u[1] * fc) / 1e6
                kayit.update(girdi=u[0], cikti=u[1], onbellek=u[2])
                if uzayan:
                    uzayan.kaydet(govde, u[0])
        elif 400 <= kod < 500:
            gercek = 0.0  # reddedilen istek faturalanmaz
    finally:  # ağ hatasında gercek None kalır: ayrılan harcanmış sayılır
        kayit["usd"] = round(kasa.kapat(kimlik, gercek), 6)
        kayit["toplam"] = round(kasa.durum()["harcanan"], 6)
        if kaydet:  # hata yükselse de maliyet deftere yazılır
            kaydet(kayit)
    return kod, tur, yanit, kayit
