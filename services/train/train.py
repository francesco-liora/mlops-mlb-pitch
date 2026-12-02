import os
from pathlib import Path
import mlflow
import mlflow.sklearn
import pandas as pd
from mlflow import MlflowClient
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import classification_report
from sklearn.pipeline import Pipeline
from xgboost import XGBClassifier

from services.train.preprocessing import preprocess_for_training

# Configuration de l'URI MLflow (DagsHub par défaut)
MLFLOW_TRACKING_URI = os.getenv("MLFLOW_TRACKING_URI")
if not MLFLOW_TRACKING_URI:
    raise RuntimeError("MLFLOW_TRACKING_URI missing: create the .env file from .env.example")
mlflow.set_tracking_uri(MLFLOW_TRACKING_URI)

EXPERIMENT_NAME = "MLB Pitch Classification"
mlflow.set_experiment(EXPERIMENT_NAME)

MODEL_NAME = "MLB_Pitch_Classifier"

# Résolution automatique de la racine du monorepo
ROOT_DIR = Path(__file__).resolve().parents[2]
RAW_DATA_DIR = ROOT_DIR / "data" / "raw"
PROCESSED_DATA_DIR = ROOT_DIR / "data" / "processed"
MERGED_TRAINING_DATA = PROCESSED_DATA_DIR / "merged_training_data.csv"


def prepare_training_data() -> Path:
    """Fusionne tous les CSV de data/raw en un seul fichier dédoublonné."""
    csv_files = sorted(RAW_DATA_DIR.glob("*.csv"))
    if not csv_files:
        raise FileNotFoundError(f"Aucun fichier CSV trouvé dans {RAW_DATA_DIR}")

    print(f"Fusion de {len(csv_files)} fichier(s) CSV depuis {RAW_DATA_DIR}...")
    df_list = [pd.read_csv(file) for file in csv_files]
    merged_df = pd.concat(df_list, ignore_index=True)

    dedup_cols = [c for c in ["game_pk", "at_bat_number", "pitch_number"] if c in merged_df.columns]
    if dedup_cols:
        merged_df = merged_df.drop_duplicates(subset=dedup_cols)
    else:
        merged_df = merged_df.drop_duplicates()

    PROCESSED_DATA_DIR.mkdir(parents=True, exist_ok=True)
    merged_df.to_csv(MERGED_TRAINING_DATA, index=False)
    print(f"Jeu de données consolidé : {len(merged_df)} lignes sauvegardées dans {MERGED_TRAINING_DATA}")

    return MERGED_TRAINING_DATA

def train_models():
    # 1. Préparation des données (fusion + preprocessing)
    training_csv = prepare_training_data()
    (
        X_train,
        X_test,
        y_train,
        y_test,
        preprocessor,
        label_encoder,
    ) = preprocess_for_training(training_csv)

    # 2. Pipelines
    rf_pipeline = Pipeline(
        steps=[
            ("preprocessor", preprocessor),
            (
                "classifier",
                RandomForestClassifier(random_state=42, n_estimators=300),
            ),
        ]
    )

    xgb_pipeline = Pipeline(
        steps=[
            ("preprocessor", preprocessor),
            (
                "classifier",
                XGBClassifier(random_state=42, n_estimators=300),
            ),
        ]
    )

    # 3. Entraînement Random Forest
    with mlflow.start_run(run_name="pipeline-rf"):
        rf_pipeline.fit(X_train, y_train)
        y_pred_rf = rf_pipeline.predict(X_test)

        report_rf = classification_report(
            y_test,
            y_pred_rf,
            target_names=label_encoder.classes_,
            output_dict=True,
            zero_division=0,
        )

        mlflow.log_params(rf_pipeline.get_params())
        mlflow.log_metric("accuracy", report_rf["accuracy"])
        mlflow.log_metric("macro_f1", report_rf["macro avg"]["f1-score"])
        mlflow.log_metric("weighted_f1", report_rf["weighted avg"]["f1-score"])

        rf_info = mlflow.sklearn.log_model(
            rf_pipeline,
            name="model",
            skops_trusted_types=["sklearn.tree._tree.Tree"],
        )

        rf_run_id = mlflow.active_run().info.run_id
        rf_f1 = report_rf["macro avg"]["f1-score"]
        rf_model_uri = rf_info.model_uri

    # 4. Entraînement XGBoost
    with mlflow.start_run(run_name="pipeline-xgb"):
        xgb_pipeline.fit(X_train, y_train)
        y_pred_xgb = xgb_pipeline.predict(X_test)

        report_xgb = classification_report(
            y_test,
            y_pred_xgb,
            target_names=label_encoder.classes_,
            output_dict=True,
            zero_division=0,
        )

        mlflow.log_params(xgb_pipeline.get_params())
        mlflow.log_metric("accuracy", report_xgb["accuracy"])
        mlflow.log_metric("macro_f1", report_xgb["macro avg"]["f1-score"])
        mlflow.log_metric("weighted_f1", report_xgb["weighted avg"]["f1-score"])

        xgb_info = mlflow.sklearn.log_model(
            xgb_pipeline,
            name="model",
            skops_trusted_types=[
                "sklearn.tree._tree.Tree",
                "xgboost.core.Booster",
                "xgboost.sklearn.XGBClassifier",
            ],
        )

        xgb_run_id = mlflow.active_run().info.run_id
        xgb_f1 = report_xgb["macro avg"]["f1-score"]
        xgb_model_uri = xgb_info.model_uri

    # 5. Sélection du meilleur modèle
    if xgb_f1 > rf_f1:
        best_run_id, best_model, best_f1, best_uri = (
            xgb_run_id,
            "pipeline-xgb",
            xgb_f1,
            xgb_model_uri,
        )
    else:
        best_run_id, best_model, best_f1, best_uri = (
            rf_run_id,
            "pipeline-rf",
            rf_f1,
            rf_model_uri,
        )

    print(f"Meilleur Run: {best_run_id} | Modèle: {best_model} | F1: {best_f1:.4f}")

    # 6. Enregistrement dans le Model Registry MLflow
    registered_model = mlflow.register_model(
        model_uri=best_uri, name=MODEL_NAME
    )

    client = MlflowClient()
    client.set_registered_model_alias(
        name=MODEL_NAME,
        alias="champion",
        version=registered_model.version,
    )

    print(
        f"Modèle version {registered_model.version} enregistré avec l'alias 'champion' !"
    )

    return {
        "best_model": best_model,
        "best_run_id": best_run_id,
        "best_f1": best_f1,
        "model_version": registered_model.version,
        "alias": "champion",
    }


if __name__ == "__main__":
    train_models()