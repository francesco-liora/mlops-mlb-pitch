from contextlib import asynccontextmanager
from typing import Optional
import logging

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel

from services.common.deps import require_role
from services.data_collection.collector import (
    DEFAULT_FIRST_NAME,
    DEFAULT_LAST_NAME,
    run_collection,
)

logger = logging.getLogger("uvicorn")


def scheduled_weekly_job():
    """Tâche exécutée automatiquement tous les lundis à 9h00."""
    logger.info("Démarrage de la collecte hebdomadaire automatique...")
    try:
        res = run_collection(
            last_name=DEFAULT_LAST_NAME,
            first_name=DEFAULT_FIRST_NAME,
            end_date=None,  # Prend automatiquement les 7 jours suivants
            push_dvc=True,
        )
        logger.info(f"Collecte hebdomadaire terminée : {res}")
    except Exception as e:
        logger.error(f"Erreur lors de la collecte automatique : {e}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Démarre le planificateur au lancement de l'API et l'arrête proprement à l'extinction."""
    scheduler = BackgroundScheduler()
    # Tous les lundis (day_of_week='mon') à 9h00
    scheduler.add_job(
        scheduled_weekly_job,
        trigger=CronTrigger(day_of_week="mon", hour=9, minute=0),
        id="weekly_mlb_collection",
        replace_existing=True,
    )
    scheduler.start()
    logger.info("Planificateur activé : collecte programmée tous les lundis à 9h00.")
    yield
    scheduler.shutdown()


app = FastAPI(
    title="MLB Pitch Data Collection Service",
    version="1.0.0",
    lifespan=lifespan,
)


class CollectionRequest(BaseModel):
    first_name: str = DEFAULT_FIRST_NAME
    last_name: str = DEFAULT_LAST_NAME
    end_date: Optional[str] = None  # Format YYYY-MM-DD (None = +7 jours auto)
    push_dvc: bool = True


@app.post("/collect", dependencies=[Depends(require_role("admin"))])
def trigger_data_collection(payload: CollectionRequest = CollectionRequest()):
    """
    Déclenche manuellement une collecte Statcast (rôle admin requis).
    - Rattrapage initial : passer {"end_date": "2026-03-29"}
    - Collecte hebdomadaire manuelle : laisser body vide {}
    """
    try:
        return run_collection(
            last_name=payload.last_name,
            first_name=payload.first_name,
            end_date=payload.end_date,
            push_dvc=payload.push_dvc,
        )
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur lors de la collecte : {str(e)}")