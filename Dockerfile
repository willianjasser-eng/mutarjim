FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
WORKDIR /app

ARG TORCH_INDEX=https://download.pytorch.org/whl/cpu
RUN pip install --no-cache-dir torch torchaudio --index-url ${TORCH_INDEX}
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
ENV HF_HOME=/app/models \
    MUTARJIM_HOST=0.0.0.0 \
    MUTARJIM_OLLAMA_URL=http://ollama:11434 \
    HF_HUB_DISABLE_TELEMETRY=1 DO_NOT_TRACK=1

EXPOSE 7860
CMD ["sh", "-c", "HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 python server.py"]
