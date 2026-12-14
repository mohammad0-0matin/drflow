FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN sed -i "s|http://deb.debian.org/debian|https://mirror.arvancloud.ir/debian|g; s|http://deb.debian.org/debian-security|https://mirror.arvancloud.ir/debian-security|g" /etc/apt/sources.list.d/debian.sources 2>/dev/null || true && apt-get update \
    && apt-get install -y --no-install-recommends libpq5 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8003

CMD ["sh", "-c", "python manage.py migrate --noinput && gunicorn config.wsgi:application --bind 0.0.0.0:8003 --workers 2"]
