import pandas as pd
import numpy as np
from hmmlearn.hmm import GaussianHMM
import joblib
import os
from sklearn.preprocessing import StandardScaler

print("Loading 4h data...")
df = pd.read_csv("BTCUSDT_4h.csv", parse_dates=["timestamp"])
df = df.set_index("timestamp").sort_index()

print("Computing features...")
df["log_return"] = np.log(df["close"] / df["close"].shift(1))
df["vol_20"]     = df["log_return"].rolling(20).std()
df["adx"]        = 25.0  # placeholder for now

df = df.dropna()

features = df[["log_return", "vol_20", "adx"]].values
print(f"Training on {len(features):,} samples...")

scaler = StandardScaler()
features_scaled = scaler.fit_transform(features)

print("Training GaussianHMM (4 states)...")
model = GaussianHMM(
    n_components=4,
    covariance_type="diag",
    n_iter=100,
    random_state=42
)
model.fit(features_scaled)

# Save cleanly
os.makedirs("../../models", exist_ok=True)
joblib.dump(model, "../../models/hmm_regime_model.pkl")
joblib.dump(scaler, "../../models/hmm_regime_scaler.pkl")   # <-- real scaler object

print("✅ Training complete!")
print("Model  saved → ../../models/hmm_regime_model.pkl")
print("Scaler saved → ../../models/hmm_regime_scaler.pkl (StandardScaler object)")
