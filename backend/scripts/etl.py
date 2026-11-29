import os
import sys
import time
import numpy as np
import pandas as pd
import yfinance as yf

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cloud_storage import AzureCloudStorage

TICKERS = ["AAPL", "MSFT", "GOOGL", "AMZN", "META", "NVDA", "JPM", "V", "JNJ", "WMT", "PG", "XOM", "SPY"]

def compute_indicators(df_close: pd.DataFrame) -> pd.DataFrame:
    features = {}
    for col in df_close.columns:
        price = df_close[col].ffill().bfill()
        features[f"{col}_close"] = price
        # Tính RSI 14 ngày
        delta = price.diff()
        gain = delta.clip(lower=0).rolling(14).mean()
        loss = (-delta.clip(upper=0)).rolling(14).mean()
        rs = gain / (loss + 1e-8)
        features[f"{col}_rsi"] = 100 - (100 / (1 + rs))
        # Tính MACD
        ema12 = price.ewm(span=12, adjust=False).mean()
        ema26 = price.ewm(span=26, adjust=False).mean()
        features[f"{col}_macd"] = ema12 - ema26
    return pd.DataFrame(features).dropna()

def run_etl():
    storage = AzureCloudStorage()
    print("1. [EXTRACT] Đang tải dữ liệu S&P 500 (2015 - nay) từ yfinance...")
    raw = yf.download(TICKERS, start="2015-01-01", progress=False)["Close"]
    raw = raw.dropna(how="all").ffill().bfill()

    # Lưu bản CSV chuẩn vào cục bộ để backend dùng mặc định
    os.makedirs("backend/data", exist_ok=True)
    raw.to_csv("backend/data/sp500_prices.csv")

    print("2. [TRANSFORM] Đang làm sạch và tính chỉ số kỹ thuật (RSI, MACD)...")
    processed_df = compute_indicators(raw)

    print("3. [LOAD & BENCHMARK] Đẩy lên Azure Blob Storage và đo hiệu năng CSV vs Parquet...")
    # Đo ghi & đọc CSV trên Cloud
    t0 = time.perf_counter()
    csv_info = storage.upload_dataframe(processed_df, "raw-data", "sp500_features.csv", fmt="csv")
    t_write_csv = round(time.perf_counter() - t0, 3)

    t0 = time.perf_counter()
    _ = storage.download_dataframe("raw-data", "sp500_features.csv", fmt="csv")
    t_read_csv = round(time.perf_counter() - t0, 3)

    # Đo ghi & đọc Parquet nén Snappy trên Cloud
    t0 = time.perf_counter()
    pq_info = storage.upload_dataframe(processed_df, "processed-data", "sp500_features.parquet", fmt="parquet")
    t_write_pq = round(time.perf_counter() - t0, 3)

    t0 = time.perf_counter()
    _ = storage.download_dataframe("processed-data", "sp500_features.parquet", fmt="parquet")
    t_read_pq = round(time.perf_counter() - t0, 3)

    print("\n=== KẾT QUẢ SO SÁNH LƯU TRỮ CLOUD ===")
    print(f"CSV     | Dung lượng: {csv_info['size_kb']} KB | Ghi Cloud: {t_write_csv}s | Đọc Cloud: {t_read_csv}s")
    print(f"Parquet | Dung lượng: {pq_info['size_kb']} KB | Ghi Cloud: {t_write_pq}s | Đọc Cloud: {t_read_pq}s")
    saving = round((1 - pq_info['size_kb'] / csv_info['size_kb']) * 100, 1)
    print(f"=> Parquet tiết kiệm {saving}% dung lượng lưu trữ trên Azure Blob Storage!")

if __name__ == "__main__":
    run_etl()