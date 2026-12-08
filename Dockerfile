FROM python:3.12-slim

WORKDIR /app

# Directorio físico persistente para SQLite en CapRover
RUN mkdir -p /data
VOLUME ["/data"]

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY main.py .

ENV DATABASE_URL="sqlite:////data/buhoremote.db"
ENV PORT=80

EXPOSE 80

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "80"]
