from fastapi import FastAPI, HTTPException, BackgroundTasks, Depends
from pydantic import BaseModel
import os
from dotenv import load_dotenv

from services.train.train import train_models
from services.common.deps import require_role

load_dotenv()

app = FastAPI(
    title="MLB Pitch - Training Service",
    description="Service d'entraînement et de sélection du modèle Champion MLB Pitch",
    version="1.0.0",
)


class TrainResponse(BaseModel):
    status: str
    best_model: str
    best_run_id: str
    best_f1: float
    model_version: str
    alias: str


@app.get("/health")
def health_check():
    """Vérification de l'état du service."""
    return {"status": "ok", "service": "train_service"}


@app.post("/train", dependencies=[Depends(require_role("admin"))])
def run_training():
    """
    Déclenche la pipeline d'entraînement des modèles (Random Forest vs XGBoost).
    Le meilleur modèle est automatiquement enregistré sur DagsHub avec l'alias 'champion'.
    """
    try:
        results = train_models()
        return TrainResponse(
            status="success",
            best_model=results["best_model"],
            best_run_id=results["best_run_id"],
            best_f1=results["best_f1"],
            model_version=str(results["model_version"]),
            alias=results["alias"],
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Erreur lors de l'entraînement: {str(e)}"
        )