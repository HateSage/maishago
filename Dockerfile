FROM python:3.12-slim
WORKDIR /app
# Uncomment for OCR support:
# RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY maishago ./maishago
EXPOSE 8000
CMD ["uvicorn", "maishago.app:app", "--host", "0.0.0.0", "--port", "8000"]
