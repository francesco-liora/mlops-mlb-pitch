from pathlib import Path
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import LabelEncoder, OneHotEncoder

VARIABLES_FOR_TRAINING = [
    "description",
    "is_home_pitcher",
    "release_speed",
    "release_pos_x",
    "release_pos_y",
    "release_pos_z",
    "release_extension",
    "release_spin_rate",
    "spin_axis",
    "p_throws",
    "pitch_name",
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

DESCRIPTION_MAPPING = {
    "called_strike": "strike",
    "swinging_strike": "strike",
    "swinging_strike_blocked": "strike",
    "blocked_ball": "other",
    "foul_tip": "foul",
    "foul_bunt": "foul",
    "missed_bunt": "other",
    "bunt_foul_tip": "foul",
    "pitchout": "other",
    "ball": "ball",
    "foul": "foul",
    "hit_into_play": "in_play",
    "hit_by_pitch": "other",
    "automatic_ball": "ball",
    "automatic_strike": "strike",
}


def preprocess_for_training(csv_file: Path):
    df = pd.read_csv(csv_file)
    df["is_home_pitcher"] = df["inning_topbot"].apply(
        lambda x: 1 if x == "Top" else 0
    )

    df = df[VARIABLES_FOR_TRAINING].copy()

    for col in COLS_TO_CONVERT:
        df[col] = df[col].astype(float)

    df = df.dropna()
    df["description_grouped"] = df["description"].map(DESCRIPTION_MAPPING)

    y = df["description_grouped"]
    X = df.drop(columns=["description", "description_grouped"])

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=123
    )

    categorical_columns = X_train.select_dtypes(
        include=["object", "category"]
    ).columns.tolist()
    numeric_columns = X_train.select_dtypes(
        exclude=["object", "category"]
    ).columns.tolist()

    preprocessor = ColumnTransformer(
        transformers=[
            (
                "categorical",
                OneHotEncoder(
                    sparse_output=False, handle_unknown="ignore"
                ),
                categorical_columns,
            ),
            ("numeric", "passthrough", numeric_columns),
        ]
    )

    label_encoder = LabelEncoder()
    y_train = label_encoder.fit_transform(y_train)
    y_test = label_encoder.transform(y_test)

    return (
        X_train,
        X_test,
        y_train,
        y_test,
        preprocessor,
        label_encoder,
    )