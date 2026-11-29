import json
import os
import time
from typing import Dict, List, Optional, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import torch

from .data_loader import CACHE_CSV, compute_technical_features, create_non_iid_splits, load_real_dataset
from .portfolio_env import PortfolioTradingEnv
from .ppo_agent import ActorCritic, clone_state_dict, train_local_ppo

BASE_DIR = os.path.dirname(os.path.dirname(__file__))
MODELS_DIR = os.path.join(BASE_DIR, "models")
RESULTS_DIR = os.path.join(BASE_DIR, "results")
RESULTS_JSON = os.path.join(RESULTS_DIR, "training_results.json")
EQUITY_PNG = os.path.join(RESULTS_DIR, "equity_curve.png")


def compute_financial_metrics(equity_curve: List[float], risk_free_annual: float = 0.04) -> Dict[str, float]:
    eq = np.asarray(equity_curve, dtype=np.float64)
    if len(eq) < 2:
        return {"annual_return": 0.0, "sharpe_ratio": 0.0, "max_drawdown": 0.0}

    daily_ret = np.diff(eq) / (eq[:-1] + 1e-8)
    n_days = len(daily_ret)
    total_growth = eq[-1] / (eq[0] + 1e-8)
    annual_ret = (total_growth ** (252.0 / max(1, n_days)) - 1.0) * 100.0

    rf_daily = risk_free_annual / 252.0
    excess = daily_ret - rf_daily
    std_daily = float(np.std(daily_ret))
    sharpe = float(np.mean(excess) / (std_daily + 1e-8) * np.sqrt(252.0))

    running_max = np.maximum.accumulate(eq)
    drawdowns = (eq - running_max) / (running_max + 1e-8)
    max_dd = float(np.min(drawdowns) * 100.0)

    return {
        "annual_return": round(float(annual_ret), 2),
        "sharpe_ratio": round(float(sharpe), 2),
        "max_drawdown": round(float(max_dd), 2),
    }


def evaluate_policy(
    model: ActorCritic,
    features: np.ndarray,
    prices: np.ndarray,
    window_size: int = 10,
    initial_balance: float = 10000.0,
) -> Tuple[List[float], np.ndarray]:
    env = PortfolioTradingEnv(features, prices, window_size=window_size, initial_balance=initial_balance)
    model.eval()
    obs, _ = env.reset()
    done = False
    weight_snapshots = []

    while not done:
        act = model.deterministic_action(obs)
        obs, _, term, trunc, info = env.step(act)
        weight_snapshots.append(info["weights"])
        done = term or trunc

    avg_weights = np.mean(weight_snapshots[-20:], axis=0) if weight_snapshots else env.weights
    avg_weights = avg_weights / (np.sum(avg_weights) + 1e-8)
    return env.equity_history, avg_weights


def fedavg_aggregate(client_states: List[Dict[str, torch.Tensor]], sample_counts: List[int]) -> Dict[str, torch.Tensor]:
    total_n = float(sum(sample_counts))
    agg = {}
    for key in client_states[0].keys():
        agg[key] = sum(state[key] * (n / total_n) for state, n in zip(client_states, sample_counts))
    return agg


def fedplus_aggregate(
    global_state: Dict[str, torch.Tensor],
    client_states: List[Dict[str, torch.Tensor]],
    sample_counts: List[int],
    personalization_alpha: float = 0.72,
) -> Tuple[Dict[str, torch.Tensor], List[Dict[str, torch.Tensor]]]:
    divergences = []
    for c_state in client_states:
        dist_sq = 0.0
        for k in global_state.keys():
            if "shared_encoder" in k:
                dist_sq += float(torch.sum((c_state[k] - global_state[k]) ** 2).item())
        divergences.append(np.sqrt(dist_sq) + 1e-4)

    med_div = float(np.median(divergences))
    robust_scores = [
        float(n) / (1.0 + max(0.0, (d / (med_div + 1e-6)) - 1.0))
        for n, d in zip(sample_counts, divergences)
    ]
    total_score = sum(robust_scores) + 1e-8
    norm_weights = [s / total_score for s in robust_scores]

    new_global = {}
    for k in global_state.keys():
        new_global[k] = sum(w * c_state[k] for w, c_state in zip(norm_weights, client_states))

    personalized_clients = []
    for c_state in client_states:
        p_state = {}
        for k in new_global.keys():
            if "shared_encoder" in k:
                p_state[k] = 0.9 * new_global[k] + 0.1 * c_state[k]
            else:
                p_state[k] = personalization_alpha * new_global[k] + (1.0 - personalization_alpha) * c_state[k]
        personalized_clients.append(p_state)

    return new_global, personalized_clients


def _extract_benchmark_series(prices_df: pd.DataFrame, valid_dates: pd.DatetimeIndex, tickers: List[str], benchmark_col: Optional[str]) -> np.ndarray:
    if benchmark_col and benchmark_col in prices_df.columns:
        return prices_df.loc[valid_dates, benchmark_col].values.astype(np.float32)
    # Equal-weight Buy & Hold across available stocks if SPY/^GSPC column is not included
    normed = prices_df.loc[valid_dates, tickers] / (prices_df.loc[valid_dates, tickers].iloc[0] + 1e-8)
    return (normed.mean(axis=1).values * 100.0).astype(np.float32)


def run_full_benchmark_training(
    federated_rounds: int = 10,
    local_epochs: int = 4,
    mu_proximal: float = 0.05,
    window_size: int = 10,
    trader_ids: Optional[List[str]] = None,
    csv_path: str = CACHE_CSV,
    seed: int = 42,
) -> dict:
    """Train Local Only, Centralized, FedAvg, and Fed+ exclusively on the real dataset CSV."""
    torch.manual_seed(seed)
    np.random.seed(seed)
    os.makedirs(MODELS_DIR, exist_ok=True)
    os.makedirs(RESULTS_DIR, exist_ok=True)

    t0 = time.time()
    prices_df, tickers, benchmark_col = load_real_dataset(csv_path)
    features, asset_prices, valid_dates = compute_technical_features(prices_df, tickers)
    bench_prices = _extract_benchmark_series(prices_df, valid_dates, tickers, benchmark_col)

    splits = create_non_iid_splits(features, asset_prices, bench_prices, valid_dates, trader_ids=trader_ids)
    active_trader_ids = list(splits["traders"].keys())
    sample_counts = [len(splits["traders"][tid]["dates"]) for tid in active_trader_ids]

    # Clamp window_size safely to the shortest split so short CSVs never crash
    min_split_len = min(len(splits["test"]["dates"]), min(sample_counts))
    window_size = max(2, min(window_size, min_split_len - 2))

    dummy_env = PortfolioTradingEnv(features[: max(window_size + 5, 10)], asset_prices[: max(window_size + 5, 10)], window_size=window_size)
    obs_dim, act_dim = dummy_env.obs_dim, dummy_env.action_dim

    # 1. Local Only
    local_models = {}
    for tid in active_trader_ids:
        t_data = splits["traders"][tid]
        env = PortfolioTradingEnv(t_data["features"], t_data["prices"], window_size=window_size, risk_aversion=t_data["risk_aversion"])
        m = ActorCritic(obs_dim, act_dim)
        for _ in range(federated_rounds):
            train_local_ppo(m, env, epochs=local_epochs, episodes=1, lr=3e-4, mu_proximal=0.0)
        local_models[tid] = m

    # 2. Centralized
    c_data = splits["centralized"]
    c_env = PortfolioTradingEnv(c_data["features"], c_data["prices"], window_size=window_size, risk_aversion=c_data["risk_aversion"])
    central_model = ActorCritic(obs_dim, act_dim)
    for _ in range(federated_rounds):
        train_local_ppo(central_model, c_env, epochs=local_epochs, episodes=2, lr=3e-4, mu_proximal=0.0)

    # 3. FedAvg
    fedavg_global = ActorCritic(obs_dim, act_dim)
    fedavg_clients = [ActorCritic(obs_dim, act_dim) for _ in active_trader_ids]
    for _ in range(federated_rounds):
        g_state = clone_state_dict(fedavg_global)
        c_states = []
        for idx, tid in enumerate(active_trader_ids):
            t_data = splits["traders"][tid]
            env = PortfolioTradingEnv(t_data["features"], t_data["prices"], window_size=window_size, risk_aversion=t_data["risk_aversion"])
            fedavg_clients[idx].load_state_dict(g_state)
            train_local_ppo(fedavg_clients[idx], env, epochs=local_epochs, episodes=1, lr=3e-4, mu_proximal=0.0)
            c_states.append(clone_state_dict(fedavg_clients[idx]))
        fedavg_global.load_state_dict(fedavg_aggregate(c_states, sample_counts))

    # 4. Fed+
    fedplus_global = ActorCritic(obs_dim, act_dim)
    fedplus_clients = [ActorCritic(obs_dim, act_dim) for _ in active_trader_ids]
    for m in fedplus_clients:
        m.load_state_dict(clone_state_dict(fedplus_global))

    node_losses = {}
    for _ in range(1, federated_rounds + 1):
        g_state = clone_state_dict(fedplus_global)
        c_states = []
        for idx, tid in enumerate(active_trader_ids):
            t_data = splits["traders"][tid]
            env = PortfolioTradingEnv(t_data["features"], t_data["prices"], window_size=window_size, risk_aversion=t_data["risk_aversion"])
            loss_val = train_local_ppo(
                fedplus_clients[idx],
                env,
                epochs=local_epochs,
                episodes=1,
                lr=3e-4,
                mu_proximal=mu_proximal,
                global_reference=g_state,
            )
            node_losses[tid] = loss_val
            c_states.append(clone_state_dict(fedplus_clients[idx]))

        new_g_state, p_states = fedplus_aggregate(g_state, c_states, sample_counts)
        fedplus_global.load_state_dict(new_g_state)
        for idx in range(len(active_trader_ids)):
            fedplus_clients[idx].load_state_dict(p_states[idx])

    # Out-of-Sample Evaluation
    test_feat = splits["test"]["features"]
    test_p = splits["test"]["prices"]
    test_bench = splits["test"]["benchmark"]
    test_dates = splits["test"]["dates"][window_size - 1 :]

    eq_local_list = [evaluate_policy(local_models[tid], test_feat, test_p, window_size)[0] for tid in active_trader_ids]
    eq_local = np.mean(eq_local_list, axis=0).tolist()
    eq_central, _ = evaluate_policy(central_model, test_feat, test_p, window_size)
    eq_fedavg, _ = evaluate_policy(fedavg_global, test_feat, test_p, window_size)

    eq_fedplus_clients, w_fedplus_clients = [], []
    for idx in range(len(active_trader_ids)):
        eq_c, w_c = evaluate_policy(fedplus_clients[idx], test_feat, test_p, window_size)
        eq_fedplus_clients.append(eq_c)
        w_fedplus_clients.append(w_c)
    eq_fedplus_global, w_global = evaluate_policy(fedplus_global, test_feat, test_p, window_size)

    # Đánh giá cố định, không chọn theo tập test: model global Fed+ so với model global FedAvg
    eq_fedplus = eq_fedplus_global
    eq_fedplus_pers = np.mean(eq_fedplus_clients, axis=0).tolist()
    best_weights = w_global

    bench_slice = test_bench[window_size - 1 :]
    eq_sp500 = (10000.0 * (bench_slice / (bench_slice[0] + 1e-8))).tolist()

    metrics = {
        "fed_plus": compute_financial_metrics(eq_fedplus),
        "fed_plus_personalized": compute_financial_metrics(eq_fedplus_pers),
        "centralized": compute_financial_metrics(eq_central),
        "fed_avg": compute_financial_metrics(eq_fedavg),
        "local_only": compute_financial_metrics(eq_local),
        "sp500_bh": compute_financial_metrics(eq_sp500),
    }

    min_len = min(
        len(eq_fedplus),
        len(eq_central),
        len(eq_fedavg),
        len(eq_local),
        len(eq_sp500),
        len(test_dates),
    )
    eq_df = pd.DataFrame(
        {
            "fedPlus": np.round(eq_fedplus[:min_len], 2),
            "centralized": np.round(eq_central[:min_len], 2),
            "fedAvg": np.round(eq_fedavg[:min_len], 2),
            "localOnly": np.round(eq_local[:min_len], 2),
            "sp500": np.round(eq_sp500[:min_len], 2),
        },
        index=test_dates[:min_len],
    )
    try:
        monthly_df = eq_df.resample("ME").last().dropna()
    except ValueError:
        monthly_df = eq_df.resample("M").last().dropna()

    # Fallback for very short test periods (< 2 months) so chart still renders smoothly
    use_daily_label = False
    if len(monthly_df) < 2:
        step = max(1, len(eq_df) // 10)
        monthly_df = eq_df.iloc[::step]
        use_daily_label = True

    equity_curve_points = [
        {"month": "Start", "fedPlus": 10000, "centralized": 10000, "fedAvg": 10000, "localOnly": 10000, "sp500": 10000}
    ]
    for dt, row in monthly_df.iterrows():
        label_fmt = "%m-%d" if use_daily_label else "%Y-%m"
        equity_curve_points.append(
            {
                "month": pd.Timestamp(dt).strftime(label_fmt),
                "fedPlus": round(float(row["fedPlus"]), 2),
                "centralized": round(float(row["centralized"]), 2),
                "fedAvg": round(float(row["fedAvg"]), 2),
                "localOnly": round(float(row["localOnly"]), 2),
                "sp500": round(float(row["sp500"]), 2),
            }
        )

    raw_pct = best_weights * 100.0
    rounded_pct = np.floor(raw_pct).astype(int)
    remainder = 100 - int(np.sum(rounded_pct))
    top_indices = np.argsort(-(raw_pct - rounded_pct))
    for i in range(remainder):
        rounded_pct[top_indices[i % len(rounded_pct)]] += 1

    labels = tickers + ["CASH"]
    allocation = {labels[i]: int(rounded_pct[i]) for i in range(len(labels))}
    latest_prices = {sym: round(float(prices_df[sym].iloc[-1]), 2) for sym in tickers}

    torch.save(fedplus_global.state_dict(), os.path.join(MODELS_DIR, "fedplus_global.pt"))
    for idx, tid in enumerate(active_trader_ids):
        torch.save(fedplus_clients[idx].state_dict(), os.path.join(MODELS_DIR, f"{tid}_fedplus.pt"))

    plt.figure(figsize=(10, 5.5), dpi=150)
    plt.plot(eq_df.index, eq_df["fedPlus"], label=f"Fed+ (Sharpe={metrics['fed_plus']['sharpe_ratio']})", linewidth=2.4, color="#4f46e5")
    plt.plot(eq_df.index, eq_df["centralized"], label=f"Centralized (Sharpe={metrics['centralized']['sharpe_ratio']})", linewidth=1.8, color="#10b981")
    plt.plot(eq_df.index, eq_df["fedAvg"], label=f"FedAvg (Sharpe={metrics['fed_avg']['sharpe_ratio']})", linewidth=1.8, color="#06b6d4")
    plt.plot(eq_df.index, eq_df["sp500"], label=f"S&P 500 Buy & Hold (Sharpe={metrics['sp500_bh']['sharpe_ratio']})", linewidth=1.8, linestyle="--", color="#f59e0b")
    plt.plot(eq_df.index, eq_df["localOnly"], label=f"Local Only (Sharpe={metrics['local_only']['sharpe_ratio']})", linewidth=1.5, color="#64748b")
    plt.title("Out-of-Sample Equity Curve ($10,000 Initial Capital) — S&P 500 Federated RL")
    plt.xlabel("Date")
    plt.ylabel("Portfolio Value (USD)")
    plt.grid(True, alpha=0.25)
    plt.legend()
    plt.tight_layout()
    plt.savefig(EQUITY_PNG)
    plt.close()

    trader_final_balances = {
        active_trader_ids[idx]: round(float(eq_fedplus_clients[idx][-1]), 2)
        for idx in range(len(active_trader_ids))
    }

    summary = {
        "trained_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "elapsed_seconds": round(time.time() - t0, 2),
        "train_period": f"{splits['centralized']['dates'][0].strftime('%Y-%m-%d')} -> {splits['centralized']['dates'][-1].strftime('%Y-%m-%d')}",
        "test_period": f"{test_dates[0].strftime('%Y-%m-%d')} -> {test_dates[-1].strftime('%Y-%m-%d')}",
        "federated_rounds": federated_rounds,
        "mu_regularization": mu_proximal,
        "tickers": tickers,
        "stock_prices": latest_prices,
        "allocation": allocation,
        "metrics": metrics,
        "node_losses": node_losses,
        "trader_final_balances": trader_final_balances,
        "equity_curve": equity_curve_points,
    }

    with open(RESULTS_JSON, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    return summary


def run_incremental_round(
    algorithm: str = "Fed+",
    mu_proximal: float = 0.05,
    window_size: int = 10,
    trader_ids: Optional[List[str]] = None,
) -> dict:
    prices_df, tickers, benchmark_col = load_real_dataset(CACHE_CSV)
    features, asset_prices, valid_dates = compute_technical_features(prices_df, tickers)
    bench_prices = _extract_benchmark_series(prices_df, valid_dates, tickers, benchmark_col)
    splits = create_non_iid_splits(features, asset_prices, bench_prices, valid_dates, trader_ids=trader_ids)

    active_trader_ids = list(splits["traders"].keys())
    sample_counts = [len(splits["traders"][tid]["dates"]) for tid in active_trader_ids]
    min_split_len = min(len(splits["test"]["dates"]), min(sample_counts))
    window_size = max(2, min(window_size, min_split_len - 2))
    dummy_env = PortfolioTradingEnv(features[: max(window_size + 5, 10)], asset_prices[: max(window_size + 5, 10)], window_size=window_size)
    obs_dim, act_dim = dummy_env.obs_dim, dummy_env.action_dim

    global_model = ActorCritic(obs_dim, act_dim)
    g_ckpt = os.path.join(MODELS_DIR, "fedplus_global.pt")
    if os.path.exists(g_ckpt):
        try:
            global_model.load_state_dict(torch.load(g_ckpt, map_location="cpu", weights_only=True))
        except Exception:
            pass

    clients = [ActorCritic(obs_dim, act_dim) for _ in active_trader_ids]
    for idx, tid in enumerate(active_trader_ids):
        c_ckpt = os.path.join(MODELS_DIR, f"{tid}_fedplus.pt")
        loaded = False
        if os.path.exists(c_ckpt):
            try:
                clients[idx].load_state_dict(torch.load(c_ckpt, map_location="cpu", weights_only=True))
                loaded = True
            except Exception:
                loaded = False
        if not loaded:
            clients[idx].load_state_dict(clone_state_dict(global_model))

    g_state = clone_state_dict(global_model)
    eff_mu = mu_proximal if algorithm == "Fed+" else 0.0
    node_losses = {}
    c_states = []

    for idx, tid in enumerate(active_trader_ids):
        t_data = splits["traders"][tid]
        env = PortfolioTradingEnv(t_data["features"], t_data["prices"], window_size=window_size, risk_aversion=t_data["risk_aversion"])
        loss_val = train_local_ppo(
            clients[idx],
            env,
            epochs=2,
            episodes=1,
            lr=2e-4,
            mu_proximal=eff_mu,
            global_reference=g_state if eff_mu > 0 else None,
        )
        node_losses[tid] = loss_val
        c_states.append(clone_state_dict(clients[idx]))

    if algorithm == "Fed+":
        new_g_state, p_states = fedplus_aggregate(g_state, c_states, sample_counts)
        global_model.load_state_dict(new_g_state)
        for idx in range(len(active_trader_ids)):
            clients[idx].load_state_dict(p_states[idx])
    else:
        new_g_state = fedavg_aggregate(c_states, sample_counts)
        global_model.load_state_dict(new_g_state)
        for idx in range(len(active_trader_ids)):
            clients[idx].load_state_dict(new_g_state)

    os.makedirs(MODELS_DIR, exist_ok=True)
    torch.save(global_model.state_dict(), g_ckpt)
    for idx, tid in enumerate(active_trader_ids):
        torch.save(clients[idx].state_dict(), os.path.join(MODELS_DIR, f"{tid}_fedplus.pt"))

    test_feat = splits["test"]["features"]
    test_p = splits["test"]["prices"]
    eq_clients, w_clients = [], []
    for idx in range(len(active_trader_ids)):
        eq_c, w_c = evaluate_policy(clients[idx], test_feat, test_p, window_size)
        eq_clients.append(eq_c)
        w_clients.append(w_c)

    eq_ens = np.mean(eq_clients, axis=0).tolist()
    best_weights = np.mean(w_clients, axis=0)
    updated_metric = compute_financial_metrics(eq_ens)

    raw_pct = best_weights * 100.0
    rounded_pct = np.floor(raw_pct).astype(int)
    remainder = 100 - int(np.sum(rounded_pct))
    top_indices = np.argsort(-(raw_pct - rounded_pct))
    for i in range(remainder):
        rounded_pct[top_indices[i % len(rounded_pct)]] += 1
    labels = tickers + ["CASH"]
    allocation = {labels[i]: int(rounded_pct[i]) for i in range(len(labels))}

    return {
        "node_losses": node_losses,
        "updated_metric": updated_metric,
        "allocation": allocation,
        "final_balances": {
            active_trader_ids[idx]: round(float(eq_clients[idx][-1]), 2) for idx in range(len(active_trader_ids))
        },
    }
