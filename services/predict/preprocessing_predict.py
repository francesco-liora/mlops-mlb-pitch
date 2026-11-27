from pathlib import Path
import io
import pandas as pd
from typing import Dict, Any, List, Union


VARIABLES_FOR_PREDICTION = [
    "is_home_pitcher",
    "release_speed",
    "release_pos_x",
    "release_pos_y",
    "release_pos_z",
    "release_extension",
    "release_spin_rate",
    "spin_axis",
    "p_throws",
    "pitch_name",  # Variable explicative catégorielle
    "pitch_number",
    "vx0",
    "vy0",
    "vz0",
    "ax",
    "ay",
    "az",
    "pfx_x",
    "pfx_z",
    "effective_speed",
    "sz_top",
    "sz_bot",
    "game_type",
    "stand",
    "age_bat",
    "n_priorpa_thisgame_player_at_bat",
    "of_fielding_alignment",
    "if_fielding_alignment",
    "balls",
    "strikes",
    "outs_when_up",
    "inning",
    "inning_topbot",
    "home_score",
    "away_score",
    "at_bat_number",
]


COLS_TO_CONVERT = [
    "pitch_number",
    "age_bat",
    "n_priorpa_thisgame_player_at_bat",
    "balls",
    "strikes",
    "outs_when_up",
    "inning",
    "home_score",
    "away_score",
    "at_bat_number",
]


def preprocess_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """
    Applique le nettoyage et le formatage minimaliste sur un DataFrame pandas.
    """
    df_copy = df.copy()

    # 1. Feature ingénierie : is_home_pitcher
    if "inning_topbot" in df_copy.columns:
        df_copy["is_home_pitcher"] = df_copy["inning_topbot"].apply(
            lambda x: 1 if str(x).strip().capitalize() == "Top" else 0
        )

    # 2. Conversion des types de colonnes
    for col in COLS_TO_CONVERT:
        if col in df_copy.columns:
            df_copy[col] = pd.to_numeric(df_copy[col], errors="coerce")

    # 3. Conserver uniquement les variables utilisées lors de l'entraînement
    existing_cols = [col for col in VARIABLES_FOR_PREDICTION if col in df_copy.columns]
    return df_copy[existing_cols]


def preprocess_for_prediction(data: Union[Dict[str, Any], List[Dict[str, Any]], bytes, Path]) -> pd.DataFrame:
    """
    Fonction polyvalente qui accepte un JSON (dict/list) OU le contenu binaire/chemin d'un fichier CSV.
    """
    # Cas 1 : Contenu binaire d'un fichier CSV téléversé (bytes)
    if isinstance(data, bytes):
        df = pd.read_csv(io.BytesIO(data))
    # Cas 2 : Chemin vers un fichier local (Path ou str)
    elif isinstance(data, (Path, str)):
        df = pd.read_csv(data)
    # Cas 3 : Dictionnaire unique (JSON)
    elif isinstance(data, dict):
        df = pd.DataFrame([data])
    # Cas 4 : Liste de dictionnaires (JSON batch)
    elif isinstance(data, list):
        df = pd.DataFrame(data)
    else:
        raise ValueError("Format de données non supporté pour la prédiction.")

    return preprocess_dataframe(df)