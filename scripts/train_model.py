"""Train, compare, and save cargo handling cost prediction pipelines."""

from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import ExtraTreesRegressor, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler


ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "dataset" / "processed" / "cargo_cost_processed.csv"
MODEL_PATH = ROOT / "artifacts" / "cargo_cost_model.joblib"
TARGET_COLUMN = "total_handling_cost_bdt"
CATEGORICAL_COLUMNS = [
    "cargo_type",
    "cargo_subtype",
    "quantity_unit",
    "operation_type",
    "handling_method",
    "handling_arrangement",
]
INTEGER_COLUMN_CANDIDATES = {
    "general_labourers",
    "crane_operators",
    "payloader_operators",
    "forklift_operators",
    "reach_stacker_operators",
    "prime_mover_operators",
    "crane_count",
    "payloader_count",
    "prime_mover_count",
    "trailer_count",
    "grab_quantity",
    "other_lifting_gear_quantity",
}


def build_preprocessor(
    numeric_columns: list[str], categorical_columns: list[str]
) -> ColumnTransformer:
    numeric_pipeline = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
        ]
    )
    categorical_pipeline = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("encoder", OneHotEncoder(handle_unknown="ignore")),
        ]
    )
    return ColumnTransformer(
        transformers=[
            ("numeric", numeric_pipeline, numeric_columns),
            ("categorical", categorical_pipeline, categorical_columns),
        ]
    )


def main() -> None:
    if not DATA_PATH.is_file():
        raise FileNotFoundError(
            f"Processed dataset not found at {DATA_PATH}. "
            "Run scripts/process_dataset.py first."
        )

    data = pd.read_csv(DATA_PATH)
    if TARGET_COLUMN not in data.columns:
        raise ValueError(f"Dataset is missing target column {TARGET_COLUMN!r}.")
    missing_categorical = set(CATEGORICAL_COLUMNS).difference(data.columns)
    if missing_categorical:
        raise ValueError(
            f"Dataset is missing categorical columns: {sorted(missing_categorical)}"
        )
    if data.empty:
        raise ValueError("Processed dataset contains no rows.")

    feature_columns = [column for column in data.columns if column != TARGET_COLUMN]
    categorical_columns = [
        column for column in CATEGORICAL_COLUMNS if column in feature_columns
    ]
    numeric_columns = [
        column for column in feature_columns if column not in categorical_columns
    ]
    integer_columns = sorted(INTEGER_COLUMN_CANDIDATES.intersection(numeric_columns))
    features = data[feature_columns]
    target = data[TARGET_COLUMN]
    if not np.isfinite(target).all():
        raise ValueError("Target column contains missing or non-finite values.")
    if data[feature_columns].isna().all().any():
        raise ValueError("A feature column contains no usable values.")

    train_features, test_features, train_target, test_target = train_test_split(
        features, target, test_size=0.2, random_state=42
    )
    candidates = {
        "Ridge Regression": Ridge(alpha=1.0),
        "Extra Trees Regressor": ExtraTreesRegressor(
            n_estimators=300, min_samples_leaf=3, random_state=42, n_jobs=-1
        ),
        "Random Forest Regressor": RandomForestRegressor(
            n_estimators=300, random_state=42, n_jobs=-1
        ),
    }

    results = []
    for name, estimator in candidates.items():
        pipeline = Pipeline(
            steps=[
                ("preprocessor", build_preprocessor(numeric_columns, categorical_columns)),
                ("regressor", estimator),
            ]
        )
        pipeline.fit(train_features, train_target)
        predictions = pipeline.predict(test_features)
        results.append(
            {
                "name": name,
                "estimator": estimator,
                "mae": float(mean_absolute_error(test_target, predictions)),
                "rmse": float(np.sqrt(mean_squared_error(test_target, predictions))),
                "r2": float(r2_score(test_target, predictions)),
            }
        )

    results.sort(key=lambda result: result["mae"])
    print(f"Holdout evaluation (20%, {len(test_target)} rows; lower MAE/RMSE is better)")
    print(f"{'Model':<26} {'MAE (BDT)':>14} {'RMSE (BDT)':>14} {'R²':>10}")
    for result in results:
        print(
            f"{result['name']:<26} {result['mae']:>14,.2f} "
            f"{result['rmse']:>14,.2f} {result['r2']:>10.4f}"
        )

    winner = results[0]
    final_pipeline = Pipeline(
        steps=[
            ("preprocessor", build_preprocessor(numeric_columns, categorical_columns)),
            ("regressor", winner["estimator"]),
        ]
    )
    final_pipeline.fit(features, target)

    bundle = {
        "pipeline": final_pipeline,
        "model_name": winner["name"],
        "metrics": {
            "mae_bdt": winner["mae"],
            "rmse_bdt": winner["rmse"],
            "r2": winner["r2"],
        },
        "feature_columns": feature_columns,
        "numeric_columns": numeric_columns,
        "categorical_columns": categorical_columns,
        "integer_columns": integer_columns,
        "category_values": {
            column: sorted(data[column].dropna().astype(str).unique().tolist())
            for column in categorical_columns
        },
        "valid_cargo_combinations": (
            data[["cargo_type", "cargo_subtype", "quantity_unit"]]
            .drop_duplicates()
            .astype(str)
            .values.tolist()
        ),
        "training_rows": len(data),
        "test_rows": len(test_target),
    }
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, MODEL_PATH, compress=3)
    print(f"Selected by lowest holdout MAE: {winner['name']}")
    print(f"Saved full-data pipeline to {MODEL_PATH}")


if __name__ == "__main__":
    main()
