#!/usr/bin/env bash
# Tek açık görevi, verilen model ve katmanlarla çalıştırır (calistir.sh içinden çağrılır).
# Girdiler ortamdan: GOREV KATMANLAR MODEL_API MODEL_TABAN SURE_SN HF_TOKEN
# MODEL_API_KEY | GEMINI_API_KEY, JUDGE_BASE_URL JUDGE_API_KEY JUDGE_MODEL
set -eu
# Google anahtarı ücretli kademede: Gemini modelleri faturalanır, burada asla çağrılmaz.
case "${MODEL_API:-} ${JUDGE_MODEL:-}" in *gemini*) echo "gemini modeli yasak (ucretli)"; exit 64;; esac
gizli=$1
kok=$PWD
cp -r giris "$RUNNER_TEMP/giris"
mkdir -p "$RUNNER_TEMP/calistirici" && cp yama.py goru_vekil.py kasa.py "$RUNNER_TEMP/calistirici/"
cd "$RUNNER_TEMP/giris"
python3 - <<'PY'
import json, os, pathlib, re
p = pathlib.Path("submission.yaml"); s = p.read_text()
s = re.sub(r"(?m)^model_api: .*$", "model_api: " + os.environ["MODEL_API"], s)
if os.environ.get("MODEL_TABAN"):
    s = re.sub(r"(?m)^model_api: .*$", lambda m: m[0] + "\nmodel_base_url: " + os.environ["MODEL_TABAN"], s)
s = re.sub(r"(?m)^  KATMANLAR: .*$", "  KATMANLAR: " + json.dumps(os.environ.get("KATMANLAR", "")), s)
s += "  SURE_SINIRI_SN: " + json.dumps(os.environ.get("SURE_SN", "16200")) + "\n"
p.write_text(s)
PY
[ -n "${PUAN:-}" ] && KATMANLAR=
case ",${KATMANLAR:-}," in *,goruntu,*) python3 "$RUNNER_TEMP/calistirici/yama.py" "$PWD" "$RUNNER_TEMP/ple";; *) unset AJAN_GORU_ANAHTARI;; esac
git init -q && git add -A && git -c user.name=ci -c user.email=ci@localhost commit -qm calisma
cd "$RUNNER_TEMP/ple"
if [ "$GOREV" = kontrol ]; then
  exec uv run python -m kit check "$RUNNER_TEMP/giris" --cancel-test
fi
if [ -n "${PUAN:-}" ]; then
  # yalnız puanlama: kayıtlı koşu klasörü şifreli paketten açılır
  curl -sSfL -o "$RUNNER_TEMP/puan.gpg" "https://github.com/$GITHUB_REPOSITORY/releases/download/puan/$PUAN"
  gpg --batch --quiet --pinentry-mode loopback --passphrase-fd 3 -d "$RUNNER_TEMP/puan.gpg" 3<<<"$PUANLA_SIFRE" | tar -xz -C "$gizli"
  uv run python eval/run.py --regrade "$gizli/kosu" || true
  [ -z "$(python3 "$kok/puan_durumu.py" "$gizli/kosu")" ]
else
  uv run python eval/run.py "$RUNNER_TEMP/giris" --tasks "$GOREV" --out "$gizli/kosu"
fi
