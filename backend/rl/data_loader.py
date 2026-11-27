import os
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

DEFAULT_BENCHMARKS = ["SPY", "^GSPC", "SP500"]
DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
CACHE_CSV = os.path.join(DATA_DIR, "sp500_prices.csv")


def load_real_dataset(csv_path: str = CACHE_CSV) -> Tuple[pd.DataFrame, List[str], Optional[str]]:
    """
    Load real S&P 500 price dataset provided by the team (CSV format: Date index + ticker columns).
    No synthetic or random data is generated.
    Returns:
      df: Cleaned DataFrame of prices
      tickers: List of asset ticker symbols (excluding benchmark column if present)
      benchmark_col: Benchmark column name ('SPY' / '^GSPC') if present, else None (equal-weight market average used)
    """
    if not os.path.exists(csv_path):
        raise FileNotFoundError(
            "Chưa có file dữ liệu thật tại backend/data/sp500_prices.csv. "
            "Vui lòng tải lên file CSV dữ liệu S&P 500 từ trang Admin hoặc đặt file vào backend/data/sp500_prices.csv."
        )

    df = pd.read_csv(csv_path, index_col=0)
    parsed_idx = pd.to_datetime(df.index, errors="coerce")
    valid_date_mask = ~parsed_idx.isna()
    if valid_date_mask.sum() >= 30:
        df = df.loc[valid_date_mask].copy()
        df.index = parsed_idx[valid_date_mask]
        df = df[~df.index.duplicated(keep="last")].sort_index()
    else:
        # Fallback if CSV has no date column: generate business-day index
        df = df.reset_index(drop=True)
        df.index = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=len(df))

    df = df.apply(pd.to_numeric, errors="coerce")
    df = df.where(df > 0).ffill().bfill()
    df = df.dropna(axis=1, how="all").dropna()

    if len(df) < 60 or len(df.columns) < 2:
        raise ValueError(
            "File CSV cần tối thiểu 60 dòng lịch sử giá hợp lệ và ít nhất 2 cột mã cổ phiếu."
        )

    benchmark_col = None
    for b in DEFAULT_BENCHMARKS:
        if b in df.columns:
            benchmark_col = b
            break

    tickers = [c for c in df.columns if c != benchmark_col]
    if not tickers:
        raise ValueError("Không tìm thấy cột mã cổ phiếu hợp lệ trong file CSV.")

    return df, tickers, benchmark_col


def compute_technical_features(
    prices: pd.DataFrame, tickers: List[str]
) -> Tuple[np.ndarray, np.ndarray, pd.DatetimeIndex]:
    """
    Compute real technical indicators per asset:
      0: Daily log return (scaled)
      1: RSI-14 normalized to [-1, 1]
      2: MACD (12, 26) normalized by price
      3: MACD Signal (9)
      4: 20-day annualized volatility
    """
    asset_df = prices[tickers].copy()
    log_ret = np.log(asset_df / asset_df.shift(1))

    delta = asset_df.diff()
    gain = delta.clip(lower=0.0).rolling(14).mean()
    loss = (-delta.clip(upper=0.0)).rolling(14).mean()
    rs = gain / (loss + 1e-8)
    rsi = 100.0 - (100.0 / (1.0 + rs))
    rsi_norm = (rsi - 50.0) / 50.0

    ema12 = asset_df.ewm(span=12, adjust=False).mean()
    ema26 = asset_df.ewm(span=26, adjust=False).mean()
    macd = (ema12 - ema26) / (asset_df + 1e-8) * 10.0
    macd_sig = macd.ewm(span=9, adjust=False).mean()

    vol20 = log_ret.rolling(20).std() * np.sqrt(252)

    valid_idx = vol20.dropna().index.intersection(rsi_norm.dropna().index)
    if len(valid_idx) < 30:
        raise ValueError("Dữ liệu sau khi tính chỉ báo RSI/MACD quá ngắn (cần ít nhất 50 phiên giao dịch).")

    t_len = len(valid_idx)
    n_assets = len(tickers)

    feat_tensor = np.zeros((t_len, n_assets, 5), dtype=np.float32)
    feat_tensor[:, :, 0] = np.clip(np.nan_to_num(log_ret.loc[valid_idx].values, nan=0.0, posinf=0.0, neginf=0.0) * 20.0, -3.0, 3.0)
    feat_tensor[:, :, 1] = np.clip(np.nan_to_num(rsi_norm.loc[valid_idx].values, nan=0.0), -1.0, 1.0)
    feat_tensor[:, :, 2] = np.clip(np.nan_to_num(macd.loc[valid_idx].values, nan=0.0, posinf=0.0, neginf=0.0), -3.0, 3.0)
    feat_tensor[:, :, 3] = np.clip(np.nan_to_num(macd_sig.loc[valid_idx].values, nan=0.0, posinf=0.0, neginf=0.0), -3.0, 3.0)
    feat_tensor[:, :, 4] = np.clip(np.nan_to_num(vol20.loc[valid_idx].values, nan=0.0, posinf=0.0, neginf=0.0), 0.0, 2.0)

    return feat_tensor, asset_df.loc[valid_idx].values.astype(np.float32), valid_idx


def create_non_iid_splits(
    features: np.ndarray,
    asset_prices: np.ndarray,
    benchmark_prices: np.ndarray,
    dates: pd.DatetimeIndex,
    trader_ids: Optional[List[str]] = None,
    test_ratio: float = 0.22,
) -> Dict[str, dict]:
    """Partition real historical dataset into Non-IID temporal/risk splits for active Trader Nodes."""
    if not trader_ids:
        trader_ids = ["trader-node-1", "trader-node-2", "trader-node-3"]

    n_total = len(dates)
    min_test = min(15, max(6, n_total // 4))
    split_idx = min(n_total - min_test, max(20, int(n_total * (1.0 - test_ratio))))

    train_feat, test_feat = features[:split_idx], features[split_idx:]
    train_p, test_p = asset_prices[:split_idx], asset_prices[split_idx:]
    train_bench, test_bench = benchmark_prices[:split_idx], benchmark_prices[split_idx:]
    train_dates, test_dates = dates[:split_idx], dates[split_idx:]

    n_train = len(train_dates)
    k = len(trader_ids)
    traders_dict = {}

    for idx, tid in enumerate(trader_ids):
        # Overlapping Non-IID temporal windows across market regimes
        win_len = max(25, int(n_train * 0.6))
        max_start = max(0, n_train - win_len)
        start_i = int((max_start * idx) / max(1, k - 1)) if k > 1 else 0
        end_i = min(n_train, start_i + win_len)
        risk_av = round(0.35 + 0.55 * (idx / max(1, k - 1)), 2) if k > 1 else 0.5
        traders_dict[tid] = {
            "features": train_feat[start_i:end_i],
            "prices": train_p[start_i:end_i],
            "dates": train_dates[start_i:end_i],
            "risk_aversion": risk_av,
        }

    return {
        "centralized": {
            "features": train_feat,
            "prices": train_p,
            "benchmark": train_bench,
            "dates": train_dates,
            "risk_aversion": 0.5,
        },
        "traders": traders_dict,
        "test": {
            "features": test_feat,
            "prices": test_p,
            "benchmark": test_bench,
            "dates": test_dates,
        },
    }
