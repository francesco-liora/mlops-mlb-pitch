FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

COPY services/predict/requirements.txt .
RUN uv pip install --system --no-cache -r requirements.txt

COPY services/__init__.py services/
COPY services/common/ services/common/
COPY services/auth/ services/auth/
COPY services/predict/ services/predict/

EXPOSE 8000

CMD ["uv", "run", "--no-sync", "uvicorn", "services.predict.app:app", "--host", "0.0.0.0", "--port", "8000", "--root-path", "/predict"]