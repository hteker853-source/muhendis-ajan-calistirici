"""Deneme düzeni yamaları (teslim koduna dokunmaz): yama.py <giris_kopyasi> <ple_kopyasi>"""
import pathlib, shutil, sys
giris, ple = map(pathlib.Path, sys.argv[1:3])


def degistir(yol, eski, yeni):
    s = yol.read_text()
    assert s.count(eski) == 1, f"yama yeri bulunamadi: {yol.name}: {eski[:40]}"
    yol.write_text(s.replace(eski, yeni))


for ad in ("goru_vekil.py", "goru_istem.py", "kasa.py"):
    shutil.copy(pathlib.Path(__file__).with_name(ad), giris / ad)
degistir(giris / "submission.yaml", "\nserve: ", "\n  && uv pip install -q --python /opt/harness/venv/bin/python pillow\nserve: ")
degistir(giris / "serve.py", 'if __name__ == "__main__":', 'import goru_vekil\ngoru_vekil.tak(globals())\n\nif __name__ == "__main__":')
# serve konteyneri yalnız bu görüntü koşusunda Google'a da çıkabilir; anahtar dosyaya değil ortama girer
degistir(ple / "kit/check.py", "return Runtime(env, sub.allowed_hosts, exceptions, notes)",
         '__import__("os").environ.get("AJAN_GORU_ANAHTARI") and env.update(AJAN_GORU_ANAHTARI=__import__("os").environ["AJAN_GORU_ANAHTARI"], AJAN_GORU_SINIR_USD=__import__("os").environ.get("AJAN_GORU_SINIR_USD", "0.10"))\n'
         '  hosts = sub.allowed_hosts + (["generativelanguage.googleapis.com:443"] if env.get("AJAN_GORU_ANAHTARI") else [])\n'
         '  return Runtime(env, hosts, exceptions, notes)')
