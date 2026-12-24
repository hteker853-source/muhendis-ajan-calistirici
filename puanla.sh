#!/usr/bin/env bash
# Kayıtlı teslimleri artan aralıklarla yeniden puanlar; ajan hiç çalışmaz (kit: eval/run.py --regrade).
# $1: gizli klasör (içinde kosu/). Olmazsa kosu/PUAN_BEKLIYOR bırakılır; puan sıfır sayılmaz.
set -u
kok=$(cd "$(dirname "$0")" && pwd)
gizli=$1
rm -f "$gizli/kosu/PUAN_BEKLIYOR"
cd "${PLE_DIZINI:-$RUNNER_TEMP/ple}" || exit 1
for bekle in ${PUAN_ARALIKLARI:-300 600 1200 2400 3600}; do
  [ -n "$(python3 "$kok/puan_durumu.py" "$gizli/kosu")" ] || exit 0
  # süre biterse beklemeyi bırak: paket yine yüklensin
  [ $(($(date +%s) + bekle)) -lt "${PUAN_SON_AN:-9999999999}" ] || break
  echo "$(date -u +%T) puan bekliyor; ${bekle} sn sonra yeniden puanlanacak"
  sleep "$bekle"
  uv run python eval/run.py --regrade "$gizli/kosu" || true
done
kalan=$(python3 "$kok/puan_durumu.py" "$gizli/kosu")
[ -z "$kalan" ] && exit 0
echo "$kalan" > "$gizli/kosu/PUAN_BEKLIYOR"
echo "puan bekliyor: $kalan"
exit 3
