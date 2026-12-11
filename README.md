# MLOps MLB Pitch

An end-to-end MLOps project: classifying MLB pitches (Statcast data) with a microservices architecture.

The project automatically collects pitch data, versions it with DVC, trains and compares two models (Random Forest and XGBoost), registers the best one in the MLflow Model Registry, and serves it through a prediction API secured with JWT.

The whole stack is **self-hosted** with Docker Compose: a MLflow tracking server, a PostgreSQL database for its metadata, and a MinIO object store (S3-compatible) for the data and the model artifacts. No external account is needed.

---

## Architecture

```
                    ┌──────────────────────┐
  Browser ─────────▶│  NGINX  (port 8080)  │
                    └──────────┬───────────┘
        ┌───────────────┬──────┴────────┬────────────────┐
        ▼               ▼               ▼                ▼
   /auth/          /collect/        /train/         /predict/
   auth:8002   data_collection:8003  train:8001    predict:8000
        │               │               │                ▲
        │               ▼               ▼                │
        │        ./data/raw  ───▶   training             │
        │               │               │                │
        │          dvc push             ▼                │
        │               │        ┌─────────────┐  loads  │
        │               │        │   MLflow    │─────────┘
        │               │        │ (port 5000) │  champion
        │               │        └──┬───────┬──┘
        │               │   metadata│       │artifacts
        │               ▼           ▼       ▼
        │        ┌──────────────┐ ┌──────────┐ ┌──────────────┐
        │        │ MinIO  "dvc" │ │ Postgres │ │MinIO "mlflow"│
        │        └──────────────┘ └──────────┘ └──────────────┘
        │
        └── issues the JWT tokens checked by the other services
```

### Application services

| Service | Purpose | NGINX prefix | Required role |
|---|---|---|---|
| `auth` | Authentication and JWT issuance | `/auth/` | none |
| `data_collection` | Statcast collection (pybaseball) and versioning with DVC | `/collect/` | `admin` |
| `train` | RF and XGBoost training, champion registration | `/train/` | `admin` |
| `predict` | Inference with the champion model (JSON or CSV) | `/predict/` | `admin` or `client` |

### Infrastructure services

| Service | Purpose | Access from your machine |
|---|---|---|
| `mlflow` | Experiment tracking and Model Registry | http://localhost:5000 |
| `postgres` | MLflow metadata (runs, parameters, metrics, model versions) | internal only |
| `minio` | S3-compatible storage: `dvc` bucket (data) and `mlflow` bucket (models, artifacts) | API: http://localhost:9000 · console: http://localhost:9001 |
| `create-buckets` | Creates the `dvc` and `mlflow` buckets at startup, then exits | — |

All services share the `mlops_net` Docker network and reach each other by service name (`http://mlflow:5000`, `http://minio:9000`).

`train` and `predict` only need `MLFLOW_TRACKING_URI`: the MLflow server proxies the artifacts to MinIO (`--serve-artifacts`), so these services never hold MinIO credentials. `data_collection` talks to MinIO directly through DVC.

The `data_collection` and `train` services share your machine's `./data` folder through a Docker volume.

---

## Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/)
- [Git](https://git-scm.com/)
- Optional, for local development: [uv](https://docs.astral.sh/uv/) and [DVC](https://dvc.org/) (`uv sync` installs `dvc[s3]`)

---

## Installation

### 1. Clone the project

```bash
git clone <REPOSITORY_URL>
cd mlops-mlb-pitch
```

> On Windows, avoid cloning into a synced folder (OneDrive, Dropbox): it can corrupt virtual environments and lock the DVC cache and Docker volumes.

### 2. Configure the environment variables

```bash
cp .env.example .env
```

Open `.env` and set your own values (no spaces around `=`):

```dotenv
# MLflow (used when running scripts on your machine; Docker overrides it with http://mlflow:5000)
MLFLOW_TRACKING_URI=http://localhost:5000

# PostgreSQL (MLflow metadata)
POSTGRES_USER=mlflow
POSTGRES_PASSWORD=<choose-a-password>
POSTGRES_DB=mlflow

# MinIO (object storage)
MINIO_ROOT_USER=admin
MINIO_ROOT_PASSWORD=<choose-a-password>

JWT_SECRET_KEY=<demo key, already filled in>
```

**About the PostgreSQL and MinIO passwords:** you choose them yourself, nobody provides them. On first startup, PostgreSQL and MinIO create their admin account with these values.

- `MINIO_ROOT_PASSWORD` must be **at least 8 characters**.
- `POSTGRES_PASSWORD` is inserted in a connection URL: use **letters and digits only** (avoid `@ : / # ? %`).
- They are only applied **on first startup**, then stored in the Docker volumes. To change them later, run `docker compose down -v` (this deletes the stored runs, models and data in MinIO) and start again.

**About `JWT_SECRET_KEY`:** `.env.example` already contains a demo key, so the project works out of the box. This key **signs the JWT tokens** issued by the `auth` service and checked by the other services. It has nothing to do with the user passwords, which are hashed separately with bcrypt in `services/auth/users.json`.

You can replace it with your own key at any time, without affecting the existing users (already issued tokens simply become invalid, so you have to log in again):

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

> ⚠️ The demo key is public, since it is in the repository: it is fine for this course, but always generate your own key for any real deployment.
>
> ⚠️ The `.env` file contains your secrets. It is excluded from Git and must **never** be committed or shared.

### 3. Start the application

```bash
docker compose up --build
```

The first build takes a few minutes. Startup order is handled automatically: PostgreSQL and MinIO start first, `create-buckets` creates the buckets, then MLflow starts, and `train` and `predict` wait until MLflow is healthy.

Check the state of the services:

```bash
docker compose ps -a
```

Expected result:
- `mlops_mlflow` and `mlops_postgres`: `Up (healthy)`;
- `mlops_create_buckets`: `Exited (0)` (this is normal, it only runs once);
- all other services: `Up`.

On first launch, the `predict` service logs `Aucun modèle Champion disponible pour l'instant` (no champion model available yet): this is expected, since no model has been trained.

---

## Usage: the full workflow

The application services go through NGINX, at `http://localhost:8080`.

| Service | Swagger documentation |
|---|---|
| Auth | http://localhost:8080/auth/docs |
| Collection | http://localhost:8080/collect/docs |
| Training | http://localhost:8080/train/docs |
| Prediction | http://localhost:8080/predict/docs |

The infrastructure interfaces are exposed directly:

| Interface | URL | Login |
|---|---|---|
| MLflow UI | http://localhost:5000 | none |
| MinIO console | http://localhost:9001 | `MINIO_ROOT_USER` / `MINIO_ROOT_PASSWORD` |

### Step 0: authenticate

In each Swagger page, click **Authorize** (the padlock), then enter a username and password. Swagger fetches the token and adds it automatically to every request.

Test accounts (defined in `services/auth/users.json`):

| Username | Password | Role | Access |
|---|---|---|---|
| `admin` | `admin123` | `admin` | all services (collection, training, reload, prediction) |
| `client` | `client123` | `client` | prediction only |

### Step 1: collect the data

At http://localhost:8080/collect/docs, run `POST /collect` with an empty body:

```json
{}
```

- **First call** (no previous collection): automatic backfill of the history, from 2022-02-24 to 2026-02-28. This takes several minutes.
- **Following calls**: collection of the week after the last collected date (never beyond yesterday).
- An automatic collection also runs **every Monday at 9:00**.

The CSV files are written to `./data/raw/`, then versioned with DVC (`dvc add data/raw` + `dvc push`): the files are uploaded to the MinIO `dvc` bucket, and `data/raw.dvc` stores their hash. The `data/raw/.sync_state.json` file stores the last collected date.

Commit the updated `data/raw.dvc` to keep track of the data version used:

```bash
git add data/raw.dvc data/.gitignore
git commit -m "Data: new collection"
```

To force an end date:

```json
{"end_date": "2026-03-31"}
```

### Step 2: train the models

At http://localhost:8080/train/docs, run `POST /train`.

The service:
1. merges and deduplicates all CSV files in `data/raw/`;
2. trains a Random Forest and an XGBoost model;
3. logs both runs (parameters, metrics, model) to MLflow;
4. registers the best model (macro F1) in the Model Registry with the `champion` alias.

You can follow the runs in the MLflow UI at http://localhost:5000 (experiment **MLB Pitch Classification**, and the **Models** tab for `MLB_Pitch_Classifier`). The model files are stored in the MinIO `mlflow` bucket.

### Step 3: load the model into the prediction service

At http://localhost:8080/predict/docs, run `POST /reload` (`admin` role).

The `predict` service loads the champion at startup only: call `/reload` after each new training to use the new champion.

### Step 4: predict

Still at http://localhost:8080/predict/docs:

- `POST /predict`: one pitch or a list of pitches as JSON (the pre-filled example works);
- `POST /predict/csv`: a CSV file.

Check the service status at any time at http://localhost:8080/predict/health.

---

## Command-line usage (curl)

```bash
# 1. Get a token
TOKEN=$(curl -s -X POST http://localhost:8080/auth/login \
  -d "username=admin&password=admin123" \
  | python -c "import sys, json; print(json.load(sys.stdin)['access_token'])")

# 2. Collect
curl -X POST http://localhost:8080/collect/collect \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d '{}'

# 3. Train
curl -X POST http://localhost:8080/train/train -H "Authorization: Bearer $TOKEN"

# 4. Reload the model
curl -X POST http://localhost:8080/predict/reload -H "Authorization: Bearer $TOKEN"

# 5. Check that a request without a token is rejected (401 expected)
curl -i -X POST http://localhost:8080/predict/predict -H "Content-Type: application/json" -d '{}'
```

---

## Data versioning with DVC (from your machine)

The DVC remote is the MinIO `dvc` bucket (`dvc remote list` shows `minio  s3://dvc  (default)`). The MinIO address and credentials are **not** stored in the DVC configuration: they are read from environment variables. In Docker, `docker-compose.yml` provides them. On your machine, export them before any `dvc push` or `dvc pull` (with the stack running):

```bash
export AWS_ENDPOINT_URL=http://localhost:9000
export AWS_ACCESS_KEY_ID=<MINIO_ROOT_USER>
export AWS_SECRET_ACCESS_KEY=<MINIO_ROOT_PASSWORD>

dvc pull          # download the data version described by data/raw.dvc
dvc status -c     # compare your local data with the MinIO remote
```

---

## User management

Users are stored in `services/auth/users.json`, with a hashed password (bcrypt) and a role (`admin` or `client`). Two accounts are provided by default: `admin` / `admin123` and `client` / `client123`.

The passwords are never stored in clear text: only their bcrypt hash is. To change a password or add a user, generate a new hash and paste it into `users.json`.

To generate the hash of a new password (local environment with uv):

```bash
uv run python -c "from services.auth.security import get_password_hash; print(get_password_hash('MyPassword'))"
```

Then rebuild the service: `docker compose up -d --build auth`.

---

## Local development (without Docker for the application services)

Start only the infrastructure in Docker, then run the services with uv:

```bash
docker compose up -d mlflow            # also starts postgres, minio and create-buckets
uv sync
uv run uvicorn services.auth.app:app --port 8000
uv run uvicorn services.predict.app:app --port 8001   # in another terminal
```

With `MLFLOW_TRACKING_URI=http://localhost:5000` in `.env`, the local services use the same MLflow server as Docker.

Each service must listen on a different port. Without NGINX, the Swagger **Authorize** button cannot reach `/auth/login`: use curl to get a token.

---

## Project structure

```
mlops-mlb-pitch/
├── docker-compose.yml
├── nginx/                    # reverse proxy configuration
├── .env.example              # configuration template (copy to .env)
├── .dvc/                     # DVC configuration (remote: MinIO "dvc" bucket)
├── data/
│   ├── raw/                  # collected CSV files + .sync_state.json (versioned with DVC)
│   ├── raw.dvc               # hash of the current data version (committed to Git)
│   └── processed/            # merged training dataset
└── services/
    ├── common/               # shared code: JWT (jwt_utils.py), FastAPI dependencies (deps.py)
    ├── auth/                 # authentication, users.json
    ├── data_collection/      # Statcast collection, DVC push and weekly scheduler
    ├── train/                # training and Model Registry
    ├── predict/              # inference
    └── mlflow/               # MLflow tracking server image (Dockerfile + requirements.txt)
```

---

## Troubleshooting

| Problem | Likely cause | Solution |
|---|---|---|
| `ports are not available ... :80`, `:8080`, `:5000`, `:9000` or `:9001` | Port already in use or reserved by Windows | Change the host port in `docker-compose.yml`, for example `"8888:80"` |
| `404 Not Found` (NGINX page) | Wrong URL prefix | Use `/auth/`, `/collect/`, `/train/` or `/predict/` |
| `{"detail":"Not Found"}` | The URL reaches the service, but the endpoint does not exist | Check the path in the service's Swagger |
| `504 Gateway Timeout` on `/collect` or `/train` | Long operation cut off by NGINX | Check `proxy_read_timeout` in the NGINX configuration; the operation keeps running in the background, follow the logs |
| `401 Unauthorized` | Missing, invalid or expired token | Click **Authorize** again |
| `403 Forbidden` | Insufficient role | Use an `admin` account |
| `503 Model not ready` on `/predict` | No champion model loaded | Run `/train`, then `/predict/reload` |
| `MLFLOW_TRACKING_URI missing` at startup | `.env` not created or incomplete | Create `.env` from `.env.example`, then `docker compose up -d` |
| `Failed to resolve 'mlflow'` | MLflow is not running, or is not on the `mlops_net` network | Check `docker compose ps -a` and `docker compose logs mlflow`; every service must declare `networks: [mlops_net]` |
| `403 ... Invalid Host header - possible DNS rebinding attack detected` | MLflow is called under a host name that is not allowed | Add that name to `--allowed-hosts` in `services/mlflow/Dockerfile` |
| `No module named 'psycopg'` in the MLflow logs | PostgreSQL driver missing in the MLflow image | Check `psycopg[binary]` in `services/mlflow/requirements.txt` and `postgresql+psycopg://` in the Dockerfile, then rebuild |
| MLflow or MinIO rejects the credentials after changing `.env` | Passwords are only applied on first startup | `docker compose down -v`, then `docker compose up --build` (deletes the stored data) |
| `config file error` on `dvc add` / `dvc push` | Invalid DVC configuration (for example a leftover remote in `.dvc/config.local`) | Run `dvc remote list` and remove the faulty section |
| `/collect` answers "already up to date" but MinIO is empty | `.sync_state.json` was updated before a failed `dvc push` | Push manually (see [Data versioning with DVC](#data-versioning-with-dvc-from-your-machine)) or delete `data/raw` and `data/raw.dvc`, then collect again |

View a service's logs:

```bash
docker compose ps -a
docker compose logs -f <auth|data_collection|train|predict|nginx|mlflow|minio|postgres>
```

Stop the application:

```bash
docker compose down        # keeps the volumes: MLflow runs, models and MinIO data are preserved
docker compose down -v     # also deletes the volumes: full reset
```

The data in `./data` is kept on your machine in both cases. The MLflow metadata and the MinIO files are stored in the `pg_data` and `minio_data` Docker volumes.

---

## Technical notes

- **MinIO image:** the official MinIO community edition no longer publishes Docker images (source-only since October 2025). The project uses the free [Chainguard](https://images.chainguard.dev/directory/image/minio/overview) build, `cgr.dev/chainguard/minio`. Since MLflow and DVC only use the S3 API, MinIO can be replaced by any S3-compatible store by changing the configuration, without touching the code.
- **MLflow version:** the version pinned in `services/mlflow/requirements.txt` must match the `mlflow` version in `uv.lock`, so that the client and the server stay compatible.