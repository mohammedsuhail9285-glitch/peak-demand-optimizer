"""Train a LightGBM 30-minute ahead kVA demand forecaster."""

from __future__ import annotations

import pickle
import sys
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, root_mean_squared_error

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from simulator import DEFAULT_DATA_PATH, generate_historical_load  # noqa: E402
from tariffs import is_peak_tod  # noqa: E402

MODEL_PATH = Path(__file__).resolve().parent / "model.pkl"
FEATURE_COLUMNS = [
    "hour",
    "day_of_week",
    "is_peak_tod",
    "kva_lag_15m",
    "kva_lag_30m",
    "rolling_mean_15m",
]


def engineer_features(df: pd.DataFrame) -> pd.DataFrame:
    """Create temporal, ToD, lag, and rolling features from 1-minute load data."""
    data = df.copy()
    data["timestamp"] = pd.to_datetime(data["timestamp"], utc=True)
    data = data.sort_values("timestamp").reset_index(drop=True)

    data["hour"] = data["timestamp"].dt.hour
    data["day_of_week"] = data["timestamp"].dt.dayofweek
    data["is_peak_tod"] = data["timestamp"].apply(lambda dt: 1 if is_peak_tod(dt) else 0)
    data["kva_lag_15m"] = data["kva"].shift(15)
    data["kva_lag_30m"] = data["kva"].shift(30)
    data["rolling_mean_15m"] = data["kva"].rolling(window=15, min_periods=1).mean()
    data["target_kva_30m"] = data["kva"].shift(-30)

    return data.dropna(subset=FEATURE_COLUMNS + ["target_kva_30m"]).reset_index(drop=True)


def train_model(
    data_path: Path = DEFAULT_DATA_PATH,
    model_path: Path = MODEL_PATH,
) -> dict[str, float]:
    """Load/generate dataset, train LightGBM regressor, evaluate, and save model.pkl."""
    if not data_path.exists():
        print(f"Dataset not found at {data_path}; generating 30-day synthetic load...")
        generate_historical_load(data_path)

    raw_df = pd.read_csv(data_path)
    feat_df = engineer_features(raw_df)

    # Time-ordered 80/20 split
    split_idx = int(len(feat_df) * 0.80)
    train_df = feat_df.iloc[:split_idx]
    val_df = feat_df.iloc[split_idx:]

    X_train, y_train = train_df[FEATURE_COLUMNS], train_df["target_kva_30m"]
    X_val, y_val = val_df[FEATURE_COLUMNS], val_df["target_kva_30m"]

    model = lgb.LGBMRegressor(
        n_estimators=200,
        learning_rate=0.05,
        num_leaves=31,
        random_state=42,
        verbose=-1,
    )
    model.fit(X_train, y_train)

    preds = model.predict(X_val)
    mae = float(mean_absolute_error(y_val, preds))
    rmse = float(root_mean_squared_error(y_val, preds))

    model_path.parent.mkdir(parents=True, exist_ok=True)
    with open(model_path, "wb") as f:
        pickle.dump({"model": model, "features": FEATURE_COLUMNS}, f)

    print(f"LightGBM trained on {len(X_train)} rows, validated on {len(X_val)} rows.")
    print(f"Validation MAE:  {mae:.2f} kVA")
    print(f"Validation RMSE: {rmse:.2f} kVA")
    print(f"Saved model to {model_path}")

    return {"mae": mae, "rmse": rmse, "train_rows": len(X_train), "val_rows": len(X_val)}


if __name__ == "__main__":
    train_model()
