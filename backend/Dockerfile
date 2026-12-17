FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8000
# OCR language packs for uploaded deeds, and Noto fonts for PDF reports in Indian scripts.
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-hin tesseract-ocr-mar tesseract-ocr-kan tesseract-ocr-tel tesseract-ocr-tam tesseract-ocr-guj tesseract-ocr-ben tesseract-ocr-asm tesseract-ocr-mal tesseract-ocr-ori tesseract-ocr-pan fonts-noto-core && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN chmod +x docker-entrypoint.sh && useradd -m appuser && mkdir -p /app/storage && chown -R appuser /app
USER appuser
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
  CMD python -c "import os,urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\",\"8000\")}/api/health/live', timeout=4)" || exit 1
ENTRYPOINT ["./docker-entrypoint.sh"]
