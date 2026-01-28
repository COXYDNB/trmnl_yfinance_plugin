# TRMNL sector plugin — Flask + Gunicorn, webhook loop runs in-app
FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=5000

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py sectors.py ./

EXPOSE 5000

# Gunicorn: 1 worker (webhook loop runs in this process), bind to PORT
CMD ["sh", "-c", "exec gunicorn -w 1 -b 0.0.0.0:${PORT:-5000} --timeout 120 --access-logfile - --error-logfile - app:app"]
