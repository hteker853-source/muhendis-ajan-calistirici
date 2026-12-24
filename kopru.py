#!/usr/bin/env python3
"""Değerlendirici (GitHub koşucusu) ile harness (sunucu) arasında köprü. Sunucu yalnız DIŞARI bağlanır.

  kopru.py dis <deger_port> <kapi_port> [<hakem_port>]   # koşucuda: eval/run.py --url ws://127.0.0.1:<deger_port>
  kopru.py ic <wss-adresi> <serve_port> [<hakem_soketi>]  # sunucuda: koşucunun kapısına bağlanır, yerel serve.py'ye aktarır
Hakem: koşucuda <hakem_port>'a gelen TCP (puanlayıcı) aynı kapıdan, /hakem yoluyla sunucudaki Claude hakem soketine gider.
KOPRU_ANAHTAR (ortam): iki tarafın ortak sırrı; olmayan bağlantı reddedilir. İleti içeriği yazdırılmaz.
"""
import asyncio, hmac, os, sys

from websockets.asyncio.client import connect
from websockets.asyncio.server import serve

ANAHTAR = os.environ["KOPRU_ANAHTAR"]
BEKLEYEN_SAYISI = 3  # aynı anda hazır tutulan boş bağlantı
AYAR = dict(max_size=None, ping_interval=20, ping_timeout=120)


async def aktar(a, b):
    async def tek(x, y):
        try:
            async for m in x:
                await y.send(m)
        finally:
            await y.close()
    await asyncio.gather(tek(a, b), tek(b, a), return_exceptions=True)


async def tcp_aktar(okur, yazar, ws):
    async def gider():
        try:
            while veri := await okur.read(65536):
                await ws.send(veri)
        finally:
            await ws.close()

    async def gelir():
        try:
            async for veri in ws:
                yazar.write(veri)
                await yazar.drain()
        finally:
            yazar.close()
    await asyncio.gather(gider(), gelir(), return_exceptions=True)


async def dis(deger_port, kapi_port, hakem_port=None):
    bos = asyncio.Queue()  # sunucunun açtığı, henüz işi olmayan bağlantılar
    hakem_bos = asyncio.Queue()

    def yetki(ws, istek):
        if not hmac.compare_digest(istek.headers.get("Authorization", ""), "Bearer " + ANAHTAR):
            return ws.respond(403, "yok\n")

    async def kapi(ws):
        bitti = asyncio.Event()
        await (hakem_bos if ws.request.path == "/hakem" else bos).put((ws, bitti))
        await asyncio.wait([asyncio.create_task(bitti.wait()), asyncio.create_task(ws.wait_closed())],
                           return_when=asyncio.FIRST_COMPLETED)

    async def yuva(kuyruk):
        while True:
            ic, bitti = await asyncio.wait_for(kuyruk.get(), 600)
            if ic.close_code is None:
                return ic, bitti

    async def hakem(okur, yazar):
        ic, bitti = await yuva(hakem_bos)
        try:
            await tcp_aktar(okur, yazar, ic)
        finally:
            bitti.set()

    async def deger(ws):
        ic, bitti = await yuva(bos)
        try:
            await aktar(ws, ic)
        finally:
            bitti.set()

    async with serve(kapi, "127.0.0.1", kapi_port, process_request=yetki, **AYAR), \
            serve(deger, "127.0.0.1", deger_port, **AYAR):
        if hakem_port:  # koşucuya dışarıdan bağlanılamaz; puanlayıcı kapları köprü ağından erişir
            await asyncio.start_server(hakem, "0.0.0.0", hakem_port)
        await asyncio.Future()


async def ic(adres, serve_port, hakem_soketi=None):
    async def bir(yenile, hakem):
        try:
            async with connect(adres + ("/hakem" if hakem else ""), additional_headers={"Authorization": "Bearer " + ANAHTAR}, proxy=None, **AYAR) as uzak:
                ilk = await uzak.recv()  # iş gelene kadar bekler
                yenile.set()
                if hakem:
                    okur, yazar = await asyncio.open_unix_connection(hakem_soketi)
                    yazar.write(ilk)
                    await tcp_aktar(okur, yazar, uzak)
                    return
                async with connect(f"ws://127.0.0.1:{serve_port}", proxy=None, **AYAR) as yerel:
                    await yerel.send(ilk)
                    await aktar(uzak, yerel)
        except Exception as e:
            print("köprü bağlantısı:", type(e).__name__, file=sys.stderr, flush=True)
            await asyncio.sleep(5)
        finally:
            yenile.set()

    gorevler = set()

    async def hazir_tut(hakem):
        while True:
            yenile = asyncio.Event()
            t = asyncio.create_task(bir(yenile, hakem))
            gorevler.add(t)
            t.add_done_callback(gorevler.discard)
            await yenile.wait()  # bu yuva iş aldı ya da düştü: yerine yenisi

    await asyncio.gather(*(hazir_tut(False) for _ in range(BEKLEYEN_SAYISI)),
                         *(hazir_tut(True) for _ in range(BEKLEYEN_SAYISI if hakem_soketi else 0)))


if __name__ == "__main__":
    if sys.argv[1] == "dis":
        asyncio.run(dis(*map(int, sys.argv[2:5])))
    else:
        asyncio.run(ic(sys.argv[2], int(sys.argv[3]), *sys.argv[4:5]))
