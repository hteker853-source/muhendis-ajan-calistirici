#!/usr/bin/env bash
# Bir komutu çalıştırır; ürettiği HİÇBİR ŞEY açık günlüğe düşmez.
# Kullanım: calistir.sh <gizli_klasor> <cikti.tar.gz.gpg> -- komut...
# Açık anahtar: SIFRE_ALICI (parmak izi/e-posta), anahtar halkası içe aktarılmış olmalı.
set -u
gizli=$1; cikti=$2; shift 3
mkdir -p "$gizli"
# tanı: her dakika bellek, disk, yük ve hakem adının çözülüp çözülmediği (şifreli pakete girer)
AD=integrate.api.nvidia.com
tani() {
  echo "$(date -u +%FT%TZ) sn=$SECONDS yuk=$(cut -d' ' -f1-3 /proc/loadavg) bellek_bos_mb=$(free -m | awk '/^Mem:/{print $7}') takas_mb=$(free -m | awk '/^Swap:/{print $3}') disk_bos=$(df -h --output=avail / | tail -1 | tr -d ' ') dns=$(timeout 10 getent hosts $AD >/dev/null && echo tamam || echo HATA)"
}
SECONDS=0
# kap başına bellek ve süreç sayısı: sunucu kabının sınırı 4 GB / 512 süreç
kaplar() { command -v docker >/dev/null && timeout 20 docker stats --no-stream --format 'kap {{.Name}} bellek={{.MemUsage}} surec={{.PIDs}}' 2>/dev/null; return 0; }
( while :; do tani; kaplar; sleep "${TANI_ARALIK_SN:-60}"; done ) >"$gizli/tani${EK:-}.txt" 2>&1 &
izleyen=$!
# iş zaman aşımından (355 dk) önce kesilsin ki günlük yine şifrelenip yüklensin
timeout --kill-after=120 "${KOMUT_SINIRI:-340m}" "$@" >"$gizli/gunluk${EK:-}.txt" 2>&1
kod=$?
kill "$izleyen" 2>/dev/null; wait "$izleyen" 2>/dev/null
{
  echo "== bitis: cikis=$kod"; tani
  echo "== son cikti"; tail -n 60 "$gizli/gunluk${EK:-}.txt"
  echo "== bellek"; free -m
  echo "== disk"; df -h
  echo "== cekirdek (bellek yetmezligi)"; sudo -n dmesg 2>/dev/null | grep -iE 'out of memory|oom-kill|killed process' | tail -5
  if [ "$kod" != 0 ]; then echo "== dns ayari"; cat /etc/resolv.conf; command -v docker >/dev/null && docker ps -a --format '{{.Names}} {{.Status}} {{.Networks}}' | tail -15; fi
} >>"$gizli/tani${EK:-}.txt" 2>&1
echo "cikis kodu: $kod"
tar -czf - -C "$gizli" . | gpg --batch --quiet --trust-model always -r "$SIFRE_ALICI" -e -o "$cikti" || { echo "sifreleme basarisiz"; exit 90; }
[ -n "${SAKLA:-}" ] || rm -rf "$gizli"  # SAKLA: puanlama adımı aynı klasörle sürer
exit $kod
