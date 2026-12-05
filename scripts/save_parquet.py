import pandas as pd
df = pd.read_csv("BTCUSDT_1m.csv")
df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
df = df.set_index("timestamp").sort_index()
df.to_parquet("BTCUSDT_1m.parquet")
print("✅ Saved as BTCUSDT_1m.parquet")
print("File size:", round(df.memory_usage(deep=True).sum() / (1024**2), 1), "MB")
