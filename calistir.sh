#!/usr/bin/env bash
# Bir komutu çalıştırır; ürettiği HİÇBİR ŞEY açık günlüğe düşmez.
# Kullanım: calistir.sh <gizli_klasor> <cikti.tar.gz.gpg> -- komut...
# Açık anahtar: SIFRE_ALICI (parmak izi/e-posta), anahtar halkası içe aktarılmış olmalı.
set -u
gizli=$1; cikti=$2; shift 3
mkdir -p "$gizli"
"$@" >"$gizli/gunluk.txt" 2>&1
kod=$?
echo "cikis kodu: $kod"
tar -czf - -C "$gizli" . | gpg --batch --quiet --trust-model always -r "$SIFRE_ALICI" -e -o "$cikti" || { echo "sifreleme basarisiz"; exit 90; }
rm -rf "$gizli"
exit $kod
