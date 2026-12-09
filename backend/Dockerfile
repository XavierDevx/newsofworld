# The read API only. The worker needs sentence-transformers and runs in GitHub Actions
# (.github/workflows/worker.yml), so this image has no ML dependencies and stays small.
# Build from the repository root:  docker build -f backend/Dockerfile -t now-api .
FROM python:3.12-slim AS build
WORKDIR /src
# dependencies from a hashed lock (backend/scripts/lock.sh), then the package itself
COPY backend/requirements-api.txt ./requirements-api.txt
RUN pip install --no-cache-dir --prefix=/install --require-hashes --no-deps -r requirements-api.txt
COPY backend/pyproject.toml ./pyproject.toml
COPY backend/now ./now
RUN pip install --no-cache-dir --prefix=/install --no-deps .

FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 NOW_SOURCES=/app/sources/sources.yaml
RUN useradd --system --create-home --uid 10001 now
COPY --from=build /install /usr/local
WORKDIR /app/backend
COPY backend/alembic.ini ./alembic.ini
COPY backend/alembic ./alembic
COPY sources /app/sources
USER now
EXPOSE 8000
# Behind Fly's proxy, which terminates TLS. uvicorn must not rewrite the client address from
# X-Forwarded-For: the API reads that header itself, and only as far as NOW_TRUSTED_PROXY_HOPS allows.
CMD ["uvicorn", "now.api:create_app_from_env", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers"]
