# Pinned by hash, like the packages: a tag or a version number can be moved to other content. How to update: CLAUDE.md
FROM python:3.13-slim@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1

WORKDIR /app
COPY requirements.txt .
RUN pip install --require-hashes -r requirements.txt

COPY alembic.ini .
COPY migrations ./migrations
COPY app ./app

# Run as non-root
RUN useradd --create-home --uid 10001 sentinel && mkdir -p /app/data /run/lab && chown sentinel /app/data /run/lab
USER sentinel

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
