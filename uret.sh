#!/usr/bin/env bash
# Tek açık görevi resmî araçla, --url kipinde koşar (calistir.sh içinden; çıktısı yalnız şifreli pakette).
# Harness sunucudadır; köprü (kopru.py dis) önceden ayaktadır. Girdi: GOREV HF_TOKEN
set -eu
gizli=$1
cd "$RUNNER_TEMP/ple"
export JUDGE_BASE_URL=http://localhost:4000/v1 JUDGE_API_KEY=yok JUDGE_MODEL=claude-opus-5-5
exec uv run python eval/run.py --url ws://127.0.0.1:8765 --name muhendis-ajan --model claude-sonnet --attempts 1 --tasks "$GOREV" --out "$gizli/kosu"
