FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
# Cloud Run gives the port in $PORT
CMD exec gunicorn -c gunicorn.conf.py -b 0.0.0.0:${PORT:-8080} wsgi:app
