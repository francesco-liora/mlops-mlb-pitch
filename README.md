# MLOps MLB Pitch
 
An end-to-end MLOps project: classifying MLB pitches (Statcast data) with a microservices architecture.
 
The project automatically collects pitch data, versions it on DagsHub, trains and compares two models (Random Forest and XGBoost), registers the best one in the MLflow Model Registry, and serves it through a prediction API secured with JWT.
 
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
        │               ▼               ▼                │
        │        DagsHub (DVC)    DagsHub (MLflow) ──────┘
        │                         Model Registry
        │                         alias "champion"
        └── issues the JWT tokens checked by the other services
```
 
| Service | Purpose | NGINX prefix | Required role |
|---|---|---|---|
| `auth` | Authentication and JWT issuance | `/auth/` | none |
| `data_collection` | Statcast collection (pybaseball) and versioning on DagsHub | `/collect/` | `admin` |
| `train` | RF and XGBoost training, champion registration | `/train/` | `admin` |
| `predict` | Inference with the champion model (JSON or CSV) | `/predict/` | `admin` or `client` |
 
The `data_collection` and `train` services share your machine's `./data` folder through a Docker volume.
 
---
 
## Prerequisites
 
- [Docker Desktop](https://www.docker.com/products/docker-desktop/)
- [Git](https://git-scm.com/)
- A [DagsHub](https://dagshub.com/) account (free)
- Optional, for local development: [uv](https://docs.astral.sh/uv/)
---
 
## Installation
 
### 1. Create your DagsHub repository
 
1. Create a DagsHub account.
2. Create a **new empty repository**, for example `mlops-mlb-pitch`.
3. Generate a token: **Settings > Tokens > Generate new token**. Save it, as it will not be shown again.
Your DagsHub repository will store **your** data (DVC) and **your** experiments and models (MLflow).
 
### 2. Clone the project
 
```bash
git clone <REPOSITORY_URL>
cd mlops-mlb-pitch
```
 
> On Windows, avoid cloning into a synced folder (OneDrive, Dropbox), which can corrupt virtual environments.
 
### 3. Configure the environment variables
 
```bash
cp .env.example .env
```
 
Open `.env` and fill in your DagsHub information (no spaces around `=`):
 
```dotenv
MLFLOW_TRACKING_USERNAME=<your-dagshub-user>
MLFLOW_TRACKING_PASSWORD=<your-dagshub-token>
MLFLOW_TRACKING_URI=https://dagshub.com/<your-user>/<your-repo>.mlflow
 
JWT_SECRET_KEY=<demo key, already filled in>
```
 
**About `JWT_SECRET_KEY`:** `.env.example` already contains a demo key, so the project works out of the box. This key **signs the JWT tokens** issued by the `auth` service and checked by the other services. It has nothing to do with the user passwords, which are hashed separately with bcrypt in `services/auth/users.json`.
 
You can replace it with your own key at any time, without affecting the existing users (already issued tokens simply become invalid, so you have to log in again):
 
```bash
python -c "import secrets; print(secrets.token_hex(32))"
```
 
> ⚠️ The demo key is public, since it is in the repository: it is fine for this course, but always generate your own key for any real deployment.
>
> ⚠️ The `.env` file contains your secrets (DagsHub token). It is excluded from Git and must **never** be committed or shared.
 
### 4. Start the application
 
```bash
docker compose up --build
```
 
The first build takes a few minutes. The services are ready when the logs show `Application startup complete` for each of them.
 
On first launch, the `predict` service logs `Aucun modèle Champion disponible pour l'instant` (no champion model available yet): this is expected, since no model has been trained.
 
---
 
## Usage: the full workflow
 
All interfaces go through NGINX, at `http://localhost:8080`.
 
| Service | Swagger documentation |
|---|---|
| Auth | http://localhost:8080/auth/docs |
| Collection | http://localhost:8080/collect/docs |
| Training | http://localhost:8080/train/docs |
| Prediction | http://localhost:8080/predict/docs |
 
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
The CSV files are written to `./data/raw/` and uploaded to your DagsHub repository. The `data/raw/.sync_state.json` file stores the last collected date.
 
To force an end date:
 
```json
{"end_date": "2026-03-31"}
```
 
### Step 2: train the models
 
At http://localhost:8080/train/docs, run `POST /train`.
 
The service:
1. merges and deduplicates all CSV files in `data/raw/`;
2. trains a Random Forest and an XGBoost model;
3. logs both runs (parameters, metrics, model) to MLflow on DagsHub;
4. registers the best model (macro F1) in the Model Registry with the `champion` alias.
You can follow the runs in the **Experiments** tab of your DagsHub repository.
 
### Step 3: load the model into the prediction service
 
At http://localhost:8080/predict/docs, run `POST /reload` (`admin` role).
 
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
 
## User management
 
Users are stored in `services/auth/users.json`, with a hashed password (bcrypt) and a role (`admin` or `client`). Two accounts are provided by default: `admin` / `admin123` and `client` / `client123`.
 
The passwords are never stored in clear text: only their bcrypt hash is. To change a password or add a user, generate a new hash and paste it into `users.json`.
 
To generate the hash of a new password (local environment with uv):
 
```bash
uv run python -c "from services.auth.security import get_password_hash; print(get_password_hash('MyPassword'))"
```
 
Then rebuild the service: `docker compose up -d --build auth`.
 
---
 
## Local development (without Docker)
 
```bash
uv sync
uv run uvicorn services.auth.app:app --port 8000
uv run uvicorn services.predict.app:app --port 8001   # in another terminal
```
 
Each service must listen on a different port. Without NGINX, the Swagger **Authorize** button cannot reach `/auth/login`: use curl to get a token.
 
---
 
## Project structure
 
```
mlops-mlb-pitch/
├── docker-compose.yml
├── nginx/                    # reverse proxy configuration
├── .env.example              # configuration template (copy to .env)
├── data/
│   ├── raw/                  # collected CSV files + .sync_state.json
│   └── processed/            # merged training dataset
└── services/
    ├── common/               # shared code: JWT (jwt_utils.py), FastAPI dependencies (deps.py)
    ├── auth/                 # authentication, users.json
    ├── data_collection/      # Statcast collection and weekly scheduler
    ├── train/                # training and Model Registry
    └── predict/              # inference
```
 
---
 
## Troubleshooting
 
| Problem | Likely cause | Solution |
|---|---|---|
| `ports are not available ... :80` or `:8080` | Port already in use or reserved by Windows | Change the NGINX port in `docker-compose.yml`, for example `"8888:80"` |
| `404 Not Found` (NGINX page) | Wrong URL prefix | Use `/auth/`, `/collect/`, `/train/` or `/predict/` |
| `{"detail":"Not Found"}` | The URL reaches the service, but the endpoint does not exist | Check the path in the service's Swagger |
| `504 Gateway Timeout` on `/collect` or `/train` | Long operation cut off by NGINX | Check `proxy_read_timeout` in the NGINX configuration; the operation keeps running in the background, follow the logs |
| `401 Unauthorized` | Missing, invalid or expired token | Click **Authorize** again |
| `403 Forbidden` | Insufficient role | Use an `admin` account |
| `503 Model not ready` on `/predict` | No champion model loaded | Run `/train`, then `/predict/reload` |
| `MLFLOW_TRACKING_URI missing` at startup | `.env` not created or incomplete | Create `.env` from `.env.example`, then `docker compose up -d` |
| DagsHub authentication error | Invalid token or wrong username | Check the `MLFLOW_TRACKING_*` variables in `.env` |
 
View a service's logs:
 
```bash
docker compose ps
docker compose logs -f <auth|data_collection|train|predict|nginx>
```
 
Stop the application:
 
```bash
docker compose down
```
 
The data in `./data` is kept on your machine.
 