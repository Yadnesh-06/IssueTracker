FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY services/issue-service/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY services/issue-service/app ./app
COPY services/issue-service/alembic ./alembic
COPY services/issue-service/alembic.ini .
COPY shared/common ./common

RUN useradd --create-home appuser && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
