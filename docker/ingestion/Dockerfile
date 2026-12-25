FROM python:3.12-slim

WORKDIR /app
RUN pip install --no-cache-dir kafka-python-ng==2.2.3 minio==7.2.20 psycopg[binary]==3.3.6
COPY ingestion /app/ingestion
ENV PYTHONUNBUFFERED=1

