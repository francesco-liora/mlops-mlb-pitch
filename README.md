# MLOps MLB Pitch
 
Projet MLOps de bout en bout : classification des lancers MLB (données Statcast) avec une architecture en microservices.
 
Le projet collecte automatiquement des données de lancers, les versionne sur DagsHub, entraîne et compare deux modèles (Random Forest et XGBoost), enregistre le meilleur dans le Model Registry MLflow, puis l'expose via une API de prédiction sécurisée par JWT.
 
---
 
## Architecture
 
```
                    ┌──────────────────────┐
  Navigateur ──────▶│  NGINX  (port 8080)  │
                    └──────────┬───────────┘
        ┌───────────────┬──────┴────────┬────────────────┐
        ▼               ▼               ▼                ▼
   /auth/          /collect/        /train/         /predict/
   auth:8002   data_collection:8003  train:8001    predict:8000
        │               │               │                ▲
        │               ▼               ▼                │
        │        ./data/raw  ───▶  entraînement          │
        │               │               │                │
        │               ▼               ▼                │
        │        DagsHub (DVC)    DagsHub (MLflow) ──────┘
        │                         Model Registry
        │                         alias "champion"
        └── émet les tokens JWT vérifiés par les autres services
```
 
| Service | Rôle | Préfixe NGINX | Rôle requis |
|---|---|---|---|
| `auth` | Authentification et émission de tokens JWT | `/auth/` | aucun |
| `data_collection` | Collecte Statcast (pybaseball) et versionnement sur DagsHub | `/collect/` | `admin` |
| `train` | Entraînement RF et XGBoost, enregistrement du champion | `/train/` | `admin` |
| `predict` | Inférence avec le modèle champion (JSON ou CSV) | `/predict/` | `admin` ou `client` |
 
Les services `data_collection` et `train` partagent le dossier `./data` de votre machine via un volume Docker.
 
---
 
## Prérequis
 
- [Docker Desktop](https://www.docker.com/products/docker-desktop/)
- [Git](https://git-scm.com/)
- Un compte [DagsHub](https://dagshub.com/) (gratuit)
- Optionnel, pour le développement local : [uv](https://docs.astral.sh/uv/)
---
 
## Installation
 
### 1. Créer votre dépôt DagsHub
 
1. Créez un compte sur DagsHub.
2. Créez un **nouveau dépôt vide**, par exemple `mlops-mlb-pitch`.
3. Générez un token : **Settings > Tokens > Generate new token**. Conservez-le, il ne sera plus affiché.
Votre dépôt DagsHub stockera **vos** données (DVC) et **vos** expériences et modèles (MLflow).
 
### 2. Cloner le projet
 
```bash
git clone https://github.com/francesco-liora/mlops-mlb-pitch.git
cd mlops-mlb-pitch
```
 
> Sous Windows, évitez de cloner dans un dossier synchronisé (OneDrive, Dropbox), qui peut corrompre les environnements virtuels.
 
### 3. Configurer les variables d'environnement
 
```bash
cp .env.example .env
```
 
Ouvrez `.env` et remplissez-le :
 
```dotenv
MLFLOW_TRACKING_URI=https://dagshub.com/<votre-user>/<votre-repo>.mlflow
MLFLOW_TRACKING_USERNAME=<votre-user-dagshub>
MLFLOW_TRACKING_PASSWORD=<votre-token-dagshub>
 
JWT_SECRET_KEY=<clé-générée>
```
 
Pour générer `JWT_SECRET_KEY` :
 
```bash
python -c "import secrets; print(secrets.token_hex(32))"
```
 
> ⚠️ Le fichier `.env` contient vos secrets. Il est exclu de Git et ne doit **jamais** être commité ni partagé.
 
### 4. Lancer l'application
 
```bash
docker compose up --build
```
 
Le premier build prend quelques minutes. Les services sont prêts quand les logs affichent `Application startup complete` pour chacun d'eux.
 
Au premier lancement, le service `predict` affiche `Aucun modèle Champion disponible pour l'instant` : c'est normal, aucun modèle n'a encore été entraîné.
 
---
 
## Utilisation : le parcours complet
 
Toutes les interfaces passent par NGINX, sur `http://localhost:8080`.
 
| Service | Documentation Swagger |
|---|---|
| Auth | http://localhost:8080/auth/docs |
| Collecte | http://localhost:8080/collect/docs |
| Entraînement | http://localhost:8080/train/docs |
| Prédiction | http://localhost:8080/predict/docs |
 
### Étape 0 : s'authentifier
 
Dans chaque Swagger, cliquez sur **Authorize** (le cadenas), puis saisissez un identifiant et un mot de passe. Swagger récupère le token et l'ajoute automatiquement à chaque requête.
 
Les comptes sont définis dans `services/auth/users.json`. Les identifiants de test vous sont communiqués par le formateur.
 
### Étape 1 : collecter les données
 
Sur http://localhost:8080/collect/docs, lancez `POST /collect` avec un body vide :
 
```json
{}
```
 
- **Premier appel** (aucune collecte précédente) : rattrapage automatique de l'historique, du 24/02/2022 au 28/02/2026. Comptez plusieurs minutes.
- **Appels suivants** : collecte de la semaine suivant la dernière collecte.
- Une collecte automatique tourne aussi **chaque lundi à 9h00**.
Les CSV sont écrits dans `./data/raw/` et envoyés sur votre dépôt DagsHub. Le fichier `data/raw/.sync_state.json` mémorise la dernière date collectée.
 
Pour forcer une date de fin :
 
```json
{"end_date": "2026-03-31"}
```
 
### Étape 2 : entraîner les modèles
 
Sur http://localhost:8080/train/docs, lancez `POST /train`.
 
Le service :
1. fusionne et dédoublonne tous les CSV de `data/raw/` ;
2. entraîne un Random Forest et un XGBoost ;
3. enregistre les deux runs (paramètres, métriques, modèle) dans MLflow sur DagsHub ;
4. enregistre le meilleur modèle (macro F1) dans le Model Registry avec l'alias `champion`.
Vous pouvez suivre les runs dans l'onglet **Experiments** de votre dépôt DagsHub.
 
### Étape 3 : charger le modèle dans le service de prédiction
 
Sur http://localhost:8080/predict/docs, lancez `POST /reload` (rôle `admin`).
 
### Étape 4 : prédire
 
Toujours sur http://localhost:8080/predict/docs :
 
- `POST /predict` : un lancer ou une liste de lancers en JSON (l'exemple pré-rempli fonctionne) ;
- `POST /predict/csv` : un fichier CSV.
Vérifiez l'état du service à tout moment sur http://localhost:8080/predict/health.
 
---
 
## Utilisation en ligne de commande (curl)
 
```bash
# 1. Obtenir un token
TOKEN=$(curl -s -X POST http://localhost:8080/auth/login \
  -d "username=<user>&password=<mot-de-passe>" \
  | python -c "import sys, json; print(json.load(sys.stdin)['access_token'])")
 
# 2. Collecter
curl -X POST http://localhost:8080/collect/collect \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d '{}'
 
# 3. Entraîner
curl -X POST http://localhost:8080/train/train -H "Authorization: Bearer $TOKEN"
 
# 4. Recharger le modèle
curl -X POST http://localhost:8080/predict/reload -H "Authorization: Bearer $TOKEN"
 
# 5. Vérifier qu'une requête sans token est bien refusée (401 attendu)
curl -i -X POST http://localhost:8080/predict/predict -H "Content-Type: application/json" -d '{}'
```
 
---
 
## Gestion des utilisateurs
 
Les utilisateurs sont stockés dans `services/auth/users.json`, avec un mot de passe hashé (bcrypt) et un rôle (`admin` ou `client`).
 
Pour générer le hash d'un nouveau mot de passe (environnement local avec uv) :
 
```bash
uv run python -c "from services.auth.security import get_password_hash; print(get_password_hash('MonMotDePasse'))"
```
 
Reconstruisez ensuite le service : `docker compose up -d --build auth`.
 
---
 
## Développement local (sans Docker)
 
```bash
uv sync
uv run uvicorn services.auth.app:app --port 8000
uv run uvicorn services.predict.app:app --port 8001   # dans un autre terminal
```
 
Chaque service doit écouter sur un port différent. Sans NGINX, le bouton **Authorize** de Swagger ne peut pas joindre `/auth/login` : utilisez curl pour obtenir un token.
 
---
 
## Structure du projet
 
```
mlops-mlb-pitch/
├── docker-compose.yml
├── nginx/                    # configuration du reverse proxy
├── .env.example              # modèle de configuration (à copier en .env)
├── data/
│   ├── raw/                  # CSV collectés + .sync_state.json
│   └── processed/            # jeu d'entraînement fusionné
└── services/
    ├── common/               # code partagé : JWT (jwt_utils.py), dépendances FastAPI (deps.py)
    ├── auth/                 # authentification, users.json
    ├── data_collection/      # collecte Statcast et planificateur hebdomadaire
    ├── train/                # entraînement et Model Registry
    └── predict/              # inférence
```
 
---
 
## Dépannage
 
| Problème | Cause probable | Solution |
|---|---|---|
| `ports are not available ... :80` ou `:8080` | Port déjà utilisé ou réservé par Windows | Changer le port de NGINX dans `docker-compose.yml`, par exemple `"8888:80"` |
| `404 Not Found` (page NGINX) | Mauvais préfixe d'URL | Utiliser `/auth/`, `/collect/`, `/train/` ou `/predict/` |
| `{"detail":"Not Found"}` | L'URL atteint le service, mais l'endpoint n'existe pas | Vérifier le chemin dans le Swagger du service |
| `504 Gateway Timeout` sur `/collect` ou `/train` | Opération longue coupée par NGINX | Vérifier `proxy_read_timeout` dans la configuration NGINX ; l'opération continue en arrière-plan, suivre les logs |
| `401 Unauthorized` | Token absent, invalide ou expiré | Refaire **Authorize** |
| `403 Forbidden` | Rôle insuffisant | Utiliser un compte `admin` |
| `503 Modèle non prêt` sur `/predict` | Aucun modèle champion chargé | Lancer `/train` puis `/predict/reload` |
| Erreur d'authentification DagsHub | `.env` incomplet ou token invalide | Vérifier `MLFLOW_TRACKING_*` dans `.env`, puis `docker compose up -d` |
 
Consulter les logs d'un service :
 
```bash
docker compose ps
docker compose logs -f <auth|data_collection|train|predict|nginx>
```
 
Arrêter l'application :
 
```bash
docker compose down
```
 
Les données de `./data` sont conservées sur votre machine.