FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

# Installation des dépendances via uv
COPY services/auth/requirements.txt .
RUN uv pip install --system --no-cache -r requirements.txt

# Copie du code partagé et du service auth
COPY services/__init__.py services/
COPY services/common/ services/common/
COPY services/auth/ services/auth/

EXPOSE 8002

CMD ["uv", "run", "--no-sync", "uvicorn", "services.auth.app:app", "--host", "0.0.0.0", "--port", "8002", "--root-path", "/auth"]