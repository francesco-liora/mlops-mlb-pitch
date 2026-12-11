import json
import subprocess
from datetime import datetime, timedelta
from pathlib import Path
from pybaseball import playerid_lookup, statcast_pitcher
import os
from dotenv import load_dotenv

load_dotenv()

RAW_DATA_DIR = Path("data/raw")
STATE_FILE = RAW_DATA_DIR / ".sync_state.json"
DVC_REMOTE = os.getenv("DVC_REMOTE", "minio")

DEFAULT_LAST_NAME = "Skubal"       
DEFAULT_FIRST_NAME = "Tarik"    
DEFAULT_LAST_DATE = "2022-02-23"
DEFAULT_INITIAL_END_DATE = "2026-02-28"


def get_pitcher_mlbam_id(last_name: str, first_name: str) -> int:
    """Recherche l'ID MLBAM d'un lanceur via pybaseball."""
    lookup_df = playerid_lookup(last_name, first_name)
    if lookup_df.empty:
        raise ValueError(f"Joueur introuvable dans pybaseball : {first_name} {last_name}")
    
    # On filtre ceux qui ont un key_mlbam valide et on prend le plus récent
    valid_players = lookup_df.dropna(subset=["key_mlbam"])
    if valid_players.empty:
        raise ValueError(f"Aucun ID MLBAM trouvé pour : {first_name} {last_name}")
        
    player_row = valid_players.sort_values(by="mlb_played_last", ascending=False).iloc[0]
    return int(player_row["key_mlbam"])


def load_sync_state() -> dict:
    """Charge l'état de synchronisation (dernière date et ID du joueur)."""
    if STATE_FILE.exists():
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_sync_state(state: dict):
    """Sauvegarde l'état de synchronisation."""
    RAW_DATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)

def sync_dvc_to_minio():
    """Versionne data/raw avec DVC et l'envoie sur le remote MinIO (bucket s3://dvc).

    Les identifiants et l'adresse de MinIO sont lus dans les variables
    d'environnement (AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, AWS_ENDPOINT_URL).
    """
    missing = [v for v in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_ENDPOINT_URL") if not os.getenv(v)]
    if missing:
        raise EnvironmentError(f"Variables manquantes pour DVC/MinIO : {', '.join(missing)}")

    for cmd in (
        ["dvc", "add", str(RAW_DATA_DIR)],      # met à jour data/raw.dvc (hash des données)
        ["dvc", "push", "-r", DVC_REMOTE],      # envoie les fichiers vers MinIO
    ):
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(f"Échec de '{' '.join(cmd)}' : {result.stderr.strip()}")

def run_collection(
    last_name: str = DEFAULT_LAST_NAME,
    first_name: str = DEFAULT_FIRST_NAME,
    end_date: str | None = None,
    push_dvc: bool = True
) -> dict:
    """
    Collecte les données Statcast d'un lanceur spécifique depuis le lendemain 
    de la dernière collecte jusqu'à `end_date` (par défaut : +7 jours).
    """
    state = load_sync_state()
    player_key = f"{first_name.lower()}_{last_name.lower()}"
    player_state = state.get(player_key, {})

    if end_date is None and not player_state:
        end_date = DEFAULT_INITIAL_END_DATE

    # 1. Récupération ou résolution de l'ID MLBAM du joueur
    player_id = player_state.get("player_id")
    if not player_id:
        player_id = get_pitcher_mlbam_id(last_name, first_name)

    # 2. Calcul de la fenêtre de dates
    last_date_str = player_state.get("last_date", DEFAULT_LAST_DATE)
    last_date_dt = datetime.strptime(last_date_str, "%Y-%m-%d")
    start_dt = last_date_dt + timedelta(days=1)

    if end_date:
        end_dt = datetime.strptime(end_date, "%Y-%m-%d")
    else:
        end_dt = start_dt + timedelta(days=6)

    yesterday = datetime.now() - timedelta(days=1)
    end_dt = min(end_dt, yesterday.replace(hour=0, minute=0, second=0, microsecond=0))  
    
    start_str = start_dt.strftime("%Y-%m-%d")
    end_str = end_dt.strftime("%Y-%m-%d")

    if start_dt > end_dt:
        return {
            "status": "skipped",
            "player": f"{first_name} {last_name} (ID: {player_id})",
            "message": f"Déjà à jour jusqu'au {last_date_str}"
        }

    # 3. Téléchargement ciblé sur le lanceur via son player_id
    df = statcast_pitcher(start_dt=start_str, end_dt=end_str, player_id=player_id)

    # Mise à jour de l'état même si 0 lancer (intersaison, blessure ou repos)
    state[player_key] = {
        "player_id": player_id,
        "last_date": end_str
    }

    if df is None or df.empty:
        save_sync_state(state)
        return {
            "status": "empty",
            "player": f"{first_name} {last_name}",
            "player_id": player_id,
            "period": f"{start_str} -> {end_str}",
            "rows_collected": 0,
            "message": "Aucun lancer enregistré sur cette période."
        }

    # 4. Sauvegarde du fichier incrémental
    RAW_DATA_DIR.mkdir(parents=True, exist_ok=True)
    output_file = RAW_DATA_DIR / f"{player_key}_{start_str}_to_{end_str}.csv"
    df.to_csv(output_file, index=False)

    save_sync_state(state)

    if push_dvc:
        sync_dvc_to_minio()

    return {
        "status": "success",
        "player": f"{first_name} {last_name}",
        "player_id": player_id,
        "period": f"{start_str} -> {end_str}",
        "rows_collected": len(df),
        "file": str(output_file),
        "dvc_pushed": push_dvc,
    }