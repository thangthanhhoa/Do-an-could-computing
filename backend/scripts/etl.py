import os
import sys
import time
import threading
import numpy as np
import pandas as pd
import yfinance as yf

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cloud_storage import AzureCloudStorage

TICKERS = ["AAPL", "MSFT", "GOOGL", "AMZN", "META", "NVDA", "JPM", "V", "JNJ", "WMT", "PG", "XOM", "SPY"]
_ETL_LOCK = threading.Lock()

def compute_indicators(df_close: pd.DataFrame) -> pd.DataFrame:
    features = {}
    for col in df_close.columns:
        price = df_close[col].ffill().bfill()
        features[f"{col}_close"] = price
        delta = price.diff()
        gain = delta.clip(lower=0).rolling(14).mean()
        loss = (-delta.clip(upper=0)).rolling(14).mean()
        rs = gain / (loss + 1e-8)
        features[f"{col}_rsi"] = 100 - (100 / (1 + rs))
        ema12 = price.ewm(span=12, adjust=False).mean()
        ema26 = price.ewm(span=26, adjust=False).mean()
        features[f"{col}_macd"] = ema12 - ema26
    return pd.DataFrame(features).dropna()

def run_etl():
    with _ETL_LOCK:
        storage = AzureCloudStorage()
        print("1. [EXTRACT] Đang tải dữ liệu S&P 500 (2015 - nay) từ yfinance...")
        raw = yf.download(TICKERS, start="2015-01-01", progress=False, threads=False)["Close"]
        raw = raw.dropna(how="all").ffill().bfill()

        # Ghi ra file tạm rồi os.replace để tránh hỏng file khi đọc/ghi đồng thời
        backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        data_dir = os.path.join(backend_dir, "data")
        os.makedirs(data_dir, exist_ok=True)
        csv_local_path = os.path.join(data_dir, "sp500_prices.csv")
        tmp_path = f"{csv_local_path}.{os.getpid()}.tmp"
        raw.to_csv(tmp_path)
        os.replace(tmp_path, csv_local_path)

        print("2. [TRANSFORM] Đang làm sạch và tính chỉ số kỹ thuật (RSI, MACD)...")
        processed_df = compute_indicators(raw)

        print("3. [LOAD & BENCHMARK] Đẩy lên Azure Blob Storage và đo hiệu năng CSV vs Parquet...")
        t0 = time.perf_counter()
        csv_info = storage.upload_dataframe(processed_df, "raw-data", "sp500_features.csv", fmt="csv")
        t_write_csv = round(time.perf_counter() - t0, 3)

        t_read_csv = 0.0
        if storage.enabled:
            t0 = time.perf_counter()
            _ = storage.download_dataframe("raw-data", "sp500_features.csv", fmt="csv")
            t_read_csv = round(time.perf_counter() - t0, 3)

        t0 = time.perf_counter()
        pq_info = storage.upload_dataframe(processed_df, "processed-data", "sp500_features.parquet", fmt="parquet")
        t_write_pq = round(time.perf_counter() - t0, 3)

        t_read_pq = 0.0
        if storage.enabled:
            t0 = time.perf_counter()
            _ = storage.download_dataframe("processed-data", "sp500_features.parquet", fmt="parquet")
            t_read_pq = round(time.perf_counter() - t0, 3)

        saving = round((1 - pq_info["size_kb"] / max(csv_info["size_kb"], 1e-6)) * 100, 1)
        return {
            "rows": len(raw),
            "tickers": list(raw.columns),
            "azure_connected": storage.enabled,
            "csv": {**csv_info, "write_sec": t_write_csv, "read_sec": t_read_csv},
            "parquet": {**pq_info, "write_sec": t_write_pq, "read_sec": t_read_pq},
            "storage_saving_pct": saving,
        }
    storage = AzureCloudStorage()
    print("1. [EXTRACT] Đang tải dữ liệu S&P 500 (2015 - nay) từ yfinance...")
    raw = yf.download(TICKERS, start="2015-01-01", progress=False, threads=False)["Close"]
    raw = raw.dropna(how="all").ffill().bfill()

    # Lưu bản CSV chuẩn vào đúng thư mục backend/data
    backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    data_dir = os.path.join(backend_dir, "data")
    os.makedirs(data_dir, exist_ok=True)
    csv_local_path = os.path.join(data_dir, "sp500_prices.csv")
    raw.to_csv(csv_local_path)

    print("2. [TRANSFORM] Đang làm sạch và tính chỉ số kỹ thuật (RSI, MACD)...")
    processed_df = compute_indicators(raw)

    print("3. [LOAD & BENCHMARK] Đẩy lên Azure Blob Storage và đo hiệu năng CSV vs Parquet...")
    t0 = time.perf_counter()
    csv_info = storage.upload_dataframe(processed_df, "raw-data", "sp500_features.csv", fmt="csv")
    t_write_csv = round(time.perf_counter() - t0, 3)

    t_read_csv = 0.0
    if storage.enabled:
        t0 = time.perf_counter()
        _ = storage.download_dataframe("raw-data", "sp500_features.csv", fmt="csv")
        t_read_csv = round(time.perf_counter() - t0, 3)

    t0 = time.perf_counter()
    pq_info = storage.upload_dataframe(processed_df, "processed-data", "sp500_features.parquet", fmt="parquet")
    t_write_pq = round(time.perf_counter() - t0, 3)

    t_read_pq = 0.0
    if storage.enabled:
        t0 = time.perf_counter()
        _ = storage.download_dataframe("processed-data", "sp500_features.parquet", fmt="parquet")
        t_read_pq = round(time.perf_counter() - t0, 3)

    saving = round((1 - pq_info["size_kb"] / max(csv_info["size_kb"], 1e-6)) * 100, 1)
    return {
        "rows": len(raw),
        "tickers": list(raw.columns),
        "azure_connected": storage.enabled,
        "csv": {**csv_info, "write_sec": t_write_csv, "read_sec": t_read_csv},
        "parquet": {**pq_info, "write_sec": t_write_pq, "read_sec": t_read_pq},
        "storage_saving_pct": saving,
    }
if __name__ == "__main__":
    run_etl()