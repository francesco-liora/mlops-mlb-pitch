import os
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Union
from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile, Depends
from pydantic import BaseModel, Field
import mlflow
import mlflow.sklearn

from services.predict.preprocessing_predict import preprocess_for_prediction
from services.common.deps import require_role

# 1. Chargement des variables d'environnement (.env)
load_dotenv()

# Serveur MLflow auto-hébergé (service "mlflow" du docker-compose).
# Les artefacts sont servis par MLflow : aucun identifiant MinIO n'est nécessaire ici.
MLFLOW_TRACKING_URI = os.getenv("MLFLOW_TRACKING_URI", "http://mlflow:5000")
mlflow.set_tracking_uri(MLFLOW_TRACKING_URI)

MODEL_NAME = "MLB_Pitch_Classifier"
MODEL_ALIAS = "champion"

# Variable globale stockant la pipeline du modèle en mémoire RAM
model_pipeline = None


def load_champion():
    global model_pipeline
    model_pipeline = mlflow.sklearn.load_model(f"models:/{MODEL_NAME}@{MODEL_ALIAS}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        load_champion()
        print("Modèle Champion chargé avec succès !")
    except Exception as e:
        print(f"Aucun modèle Champion disponible pour l'instant : {e}")
    yield


app = FastAPI(
    title="MLB Pitch - Prediction Service",
    description="API d'inférence pour la classification des lancers MLB (Modèle Champion)",
    version="1.0.0",
    lifespan=lifespan,
)


class PitchData(BaseModel):
    inning_topbot: str = Field(..., example="Top")
    pitch_name: str = Field(..., example="4-Seam Fastball")  # <--- AJOUT ICI
    release_speed: float = Field(..., example=95.5)
    release_pos_x: float = Field(..., example=-1.5)
    release_pos_y: float = Field(..., example=54.5)
    release_pos_z: float = Field(..., example=6.0)
    release_extension: float = Field(..., example=6.5)
    release_spin_rate: float = Field(..., example=2300.0)
    spin_axis: float = Field(..., example=180.0)
    p_throws: str = Field(..., example="R")
    pitch_number: int = Field(..., example=1)
    vx0: float = Field(..., example=2.1)
    vy0: float = Field(..., example=-138.5)
    vz0: float = Field(..., example=-6.2)
    ax: float = Field(..., example=-7.3)
    ay: float = Field(..., example=28.1)
    az: float = Field(..., example=-14.2)
    pfx_x: float = Field(..., example=-0.5)
    pfx_z: float = Field(..., example=1.2)
    effective_speed: float = Field(..., example=96.1)
    sz_top: float = Field(..., example=3.4)
    sz_bot: float = Field(..., example=1.6)
    game_type: str = Field(..., example="R")
    stand: str = Field(..., example="L")
    age_bat: int = Field(..., example=27)
    n_priorpa_thisgame_player_at_bat: int = Field(..., example=1)
    of_fielding_alignment: str = Field(..., example="Standard")
    if_fielding_alignment: str = Field(..., example="Standard")
    balls: int = Field(..., example=0)
    strikes: int = Field(..., example=0)
    outs_when_up: int = Field(..., example=0)
    inning: int = Field(..., example=1)
    home_score: int = Field(..., example=0)
    away_score: int = Field(..., example=0)
    at_bat_number: int = Field(..., example=1)


class PredictResponse(BaseModel):
    status: str
    total_predictions: int
    predictions: List[str]


@app.get("/health")
def health_check():
    """Vérification de l'état du service et de la disponibilité du modèle."""
    if model_pipeline is None:
        raise HTTPException(status_code=503, detail="Modèle non chargé")
    return {"status": "ok", "service": "predict_service", "model_loaded": True}


@app.post("/reload", dependencies=[Depends(require_role("admin"))])
def reload_model():
    """Recharge le modèle Champion (à appeler après un entraînement)."""
    try:
        load_champion()
        return {"status": "ok", "message": "Modèle Champion rechargé"}
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Chargement impossible : {e}")



@app.post("/predict", response_model=PredictResponse, dependencies=[Depends(require_role("admin", "client"))])
def predict_json(payload: Union[PitchData, List[PitchData]]):
    """
    Prédiction à partir d'un objet JSON (unique ou liste/batch).
    """
    if model_pipeline is None:
        raise HTTPException(status_code=503, detail="Modèle non prêt ou non disponible")

    try:
        # Conversion du payload Pydantic en dictionnaire
        if isinstance(payload, list):
            raw_data = [item.model_dump() for item in payload]
        else:
            raw_data = payload.model_dump()

        # Prétraitement
        df_input = preprocess_for_prediction(raw_data)

        # Inférence avec la pipeline complète MLflow
        preds = model_pipeline.predict(df_input)

        return PredictResponse(
            status="success",
            total_predictions=len(preds),
            predictions=[str(p) for p in preds],)  

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur d'inférence JSON : {str(e)}")


@app.post("/predict/csv", dependencies=[Depends(require_role("admin", "client"))])
async def predict_csv(file: UploadFile = File(...)):
    """
    Prédiction à partir d'un fichier CSV téléversé.
    """
    if model_pipeline is None:
        raise HTTPException(status_code=503, detail="Modèle non prêt ou non disponible")

    if not file.filename.endswith(".csv"):
        raise HTTPException(status_code=400, detail="Le fichier téléversé doit être un fichier CSV.")

    try:
        # Lecture binaire du fichier en mémoire
        contents = await file.read()

        # Prétraitement
        df_input = preprocess_for_prediction(contents)

        # Inférence
        preds = model_pipeline.predict(df_input)

        return PredictResponse(
            status="success",
            total_predictions=len(preds),
            predictions=[str(p) for p in preds], )
            
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur lors du traitement du fichier CSV : {str(e)}")