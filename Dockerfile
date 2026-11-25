FROM python:3.12-slim

WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN python -m pip install --no-cache-dir -r backend/requirements.txt gunicorn

COPY backend backend
COPY frontend frontend
COPY database database

ENV FLASK_HOST=0.0.0.0
ENV FLASK_PORT=8000
EXPOSE 8000

CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--workers", "2", "backend.app:create_app()"]
