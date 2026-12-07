#!/usr/bin/env bash
# مترجم - التثبيت على لينكس (Ubuntu / Debian). يحتاج إنترنت مرة وحدة فقط.
#
#   ./install.sh              تثبيت كامل (الأفضل لجهاز فيه كرت شاشة NVIDIA)
#   ./install.sh --light      نسخة أخف للأجهزة العادية والـ VM بدون كرت شاشة
#   ./install.sh --cpu        بدون مكتبات كرت الشاشة (تحميل أصغر)
#   ./install.sh --no-llm     بدون نموذج التقرير العام
#   ./install.sh --add-mms lug,crs   إضافة حزم صوت للغات معينة لاحقاً
set -euo pipefail
cd "$(dirname "$0")"
ROOT="$(pwd)"

CPU=0; LIGHT=0; LLM=1; ADD_MMS=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --cpu) CPU=1 ;;
    --light) LIGHT=1 ;;
    --no-llm) LLM=0 ;;
    --add-mms) ADD_MMS="$2"; shift ;;
    *) echo "خيار غير معروف: $1"; exit 1 ;;
  esac
  shift
done

export HF_HOME="$ROOT/models"
mkdir -p "$HF_HOME" data

if [[ -n "$ADD_MMS" ]]; then
  source .venv/bin/activate
  python download_models.py --add-mms "$ADD_MMS"
  exit 0
fi

echo "==> حزم النظام"
if command -v apt-get >/dev/null; then
  sudo apt-get update -y
  sudo apt-get install -y ffmpeg python3 python3-venv python3-pip curl
elif command -v dnf >/dev/null; then
  sudo dnf install -y ffmpeg python3 python3-pip curl
else
  echo "ثبّت يدوياً: ffmpeg و python3 و python3-venv و curl"
fi

echo "==> بيئة بايثون"
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip wheel

if [[ $CPU -eq 0 ]] && ! command -v nvidia-smi >/dev/null; then
  echo "   ما فيه كرت شاشة NVIDIA، بيتم التثبيت للمعالج."
  CPU=1
fi
if [[ $CPU -eq 1 ]]; then
  pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu
else
  pip install torch torchaudio
fi
pip install -r requirements.txt

echo "==> تحميل النماذج (مرة وحدة)"
if [[ $LIGHT -eq 1 ]]; then
  python download_models.py --whisper medium
  LLM_MODEL="qwen2.5:3b"
else
  python download_models.py
  LLM_MODEL="qwen2.5:7b"
fi

if [[ $LLM -eq 1 ]]; then
  echo "==> نموذج التقرير العام (Ollama: $LLM_MODEL)"
  if ! command -v ollama >/dev/null; then
    curl -fsSL https://ollama.com/install.sh | sh
  fi
  (ollama list >/dev/null 2>&1) || (ollama serve >/dev/null 2>&1 &) ; sleep 3
  ollama pull "$LLM_MODEL"
fi

cat > .env <<EOF
MUTARJIM_LLM=$LLM_MODEL
MUTARJIM_DEFAULT_QUALITY=$([[ $LIGHT -eq 1 ]] && echo balanced || echo best)
EOF

chmod +x run.sh
echo
echo "تم التثبيت. شغّل التطبيق بـ:  ./run.sh"
echo "ومن هنا ورايح تقدر تفصل الإنترنت نهائياً."
