FROM python:3.14-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home digipay
COPY encryption.txt .
RUN pip install --no-cache-dir -r encryption.txt
COPY . .
RUN python manage.py collectstatic --noinput
USER digipay
EXPOSE 8000
CMD ["sh","-ec","python manage.py migrate --noinput && python manage.py checkkey && python manage.py demo --preview && exec gunicorn campus.wsgi --bind 0.0.0.0:${PORT:-8000} --workers ${WEB_CONCURRENCY:-2} --worker-class sync --timeout 60"]
