FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

COPY services/data_collection/requirements.txt .
RUN uv pip install --system --no-cache -r requirements.txt

COPY services/__init__.py services/
COPY services/common/ services/common/
COPY services/auth/ services/auth/
COPY services/data_collection/ services/data_collection/

EXPOSE 8003

CMD ["uv", "run", "--no-sync", "uvicorn", "services.data_collection.app:app", "--host", "0.0.0.0", "--port", "8003", "--root-path", "/collect"]