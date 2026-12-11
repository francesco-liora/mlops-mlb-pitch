FROM python:3.11-slim
 
WORKDIR /mlflow
 
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
 
EXPOSE 5000
 
# Postgres = métadonnées (runs, métriques, registry) / MinIO = fichiers d'artefacts
# --allowed-hosts : noms sous lesquels les autres services appellent MLflow
CMD mlflow server \
    --host 0.0.0.0 \
    --port 5000 \
    --backend-store-uri "postgresql+psycopg://${POSTGRES_USER}:${POSTGRES_PASSWORD}@postgres:5432/${POSTGRES_DB}" \
    --artifacts-destination s3://mlflow \
    --serve-artifacts \
    --allowed-hosts "mlflow,mlflow:5000,localhost,localhost:5000,127.0.0.1,127.0.0.1:5000"
 