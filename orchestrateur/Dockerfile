FROM python:3.12-alpine

WORKDIR /app

RUN pip install --no-cache-dir flask gunicorn

COPY app.py /app/app.py
COPY static /app/static

USER 10001:10001

CMD ["gunicorn", "--workers", "1", "--threads", "4", "--timeout", "120", "--bind", "127.0.0.1:8080", "app:app"]
