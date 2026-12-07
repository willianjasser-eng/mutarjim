#!/usr/bin/env bash
# مترجم - التشغيل (بدون إنترنت)
#   ./run.sh          يفتح على هذا الجهاز فقط: http://localhost:7860
#   ./run.sh --lan    يسمح بفتحه من جهاز ثاني في نفس الشبكة (مثلاً من خارج الـ VM)
set -euo pipefail
cd "$(dirname "$0")"
ROOT="$(pwd)"

[[ -f .env ]] && set -a && source .env && set +a
export HF_HOME="$ROOT/models"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 DO_NOT_TRACK=1
export MUTARJIM_HOST="${MUTARJIM_HOST:-127.0.0.1}"

if [[ "${1:-}" == "--lan" ]]; then
  export MUTARJIM_HOST=0.0.0.0
  echo "تنبيه: التطبيق بيكون متاح لأي جهاز في نفس الشبكة. استخدمه في شبكة تثق فيها فقط."
fi

if command -v ollama >/dev/null && ! ollama list >/dev/null 2>&1; then
  (OLLAMA_HOST=127.0.0.1 ollama serve >/dev/null 2>&1 &)
  sleep 2
fi

source .venv/bin/activate
exec python server.py
