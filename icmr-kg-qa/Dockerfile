FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt pyproject.toml ./
RUN pip install --no-cache-dir -r requirements.txt pytesseract
COPY src ./src
COPY data/catalog ./data/catalog
COPY data/fixtures ./data/fixtures
COPY eval ./eval
ENV PYTHONPATH=/app/src PYTHONUNBUFFERED=1
EXPOSE 8000
HEALTHCHECK CMD python -c "import httpx;httpx.get('http://localhost:8000/health').raise_for_status()"
CMD ["uvicorn", "stwkg.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]
