# Çizim okuyucuya verilen kurallar (yalnız deneme düzeni).
KURAL = """Transcribe this engineering drawing completely. Do NOT summarise: write out every
title-block field (project number, drawn, checked, dates, sheet number, revision rows),
every table row, dimension, tag and note exactly as printed.
Never present a guess as read. If you are not sure of a character or value, write
[uncertain: your best reading]; if you cannot read it, write [unreadable]. Write nothing
that is not visibly on the image; an area with no text gets no text."""

PARCA = "This is one part ({yer}) of a larger sheet; items may be cut at the edges, mark cut items as uncertain.\n"


def parcalar_kutulari(en, boy, sutun=3, satir=2, ortusme=0.12):
    """Örtüşen parçaların adı ve kesim kutusu."""
    g, y = en / sutun, boy / satir
    for r in range(satir):
        for c in range(sutun):
            yield (f"row {r + 1}/{satir}, column {c + 1}/{sutun}",
                   (max(0, int((c - ortusme) * g)), max(0, int((r - ortusme) * y)),
                    min(en, int((c + 1 + ortusme) * g)), min(boy, int((r + 1 + ortusme) * y))))
