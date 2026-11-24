from typing import Optional, Tuple

import gymnasium as gym
import numpy as np
from gymnasium import spaces


def softmax_weights(logits: np.ndarray) -> np.ndarray:
    shifted = np.clip(logits, -10.0, 10.0)
    shifted = shifted - np.max(shifted)
    exp_v = np.exp(shifted)
    return (exp_v / (np.sum(exp_v) + 1e-8)).astype(np.float32)


class PortfolioTradingEnv(gym.Env):
    """
    Gymnasium environment for S&P 500 Asset Allocation.
    - State: Historical window of technical features [window_size, n_assets, n_features] flattened
             + current portfolio weights [n_assets + 1] (stocks + CASH).
    - Action: Continuous vector in R^(n_assets + 1), mapped via Softmax to target portfolio weights w_t.
    - Reward: Risk-adjusted log return after 0.1% transaction costs.
    """

    metadata = {"render_modes": []}

    def __init__(
        self,
        features: np.ndarray,
        prices: np.ndarray,
        window_size: int = 10,
        initial_balance: float = 10000.0,
        transaction_cost: float = 0.001,
        risk_aversion: float = 0.5,
    ):
        super().__init__()
        self.features = features.astype(np.float32)
        self.prices = prices.astype(np.float32)
        self.window_size = window_size
        self.initial_balance = initial_balance
        self.transaction_cost = transaction_cost
        self.risk_aversion = risk_aversion

        self.n_steps, self.n_assets, self.n_features = self.features.shape
        self.action_dim = self.n_assets + 1  # N stocks + 1 CASH
        self.obs_dim = self.window_size * self.n_assets * self.n_features + self.action_dim

        self.action_space = spaces.Box(
            low=-5.0, high=5.0, shape=(self.action_dim,), dtype=np.float32
        )
        self.observation_space = spaces.Box(
            low=-10.0, high=10.0, shape=(self.obs_dim,), dtype=np.float32
        )

        self.current_step = self.window_size
        self.weights = np.zeros(self.action_dim, dtype=np.float32)
        self.weights[-1] = 1.0  # Start 100% in CASH
        self.portfolio_value = self.initial_balance
        self.equity_history = [self.initial_balance]
        self.return_history = []

    def _get_obs(self) -> np.ndarray:
        window_feat = self.features[self.current_step - self.window_size : self.current_step]
        return np.concatenate([window_feat.reshape(-1), self.weights]).astype(np.float32)

    def reset(
        self, *, seed: Optional[int] = None, options: Optional[dict] = None
    ) -> Tuple[np.ndarray, dict]:
        super().reset(seed=seed)
        self.current_step = self.window_size
        self.weights = np.zeros(self.action_dim, dtype=np.float32)
        self.weights[-1] = 1.0
        self.portfolio_value = float(self.initial_balance)
        self.equity_history = [self.portfolio_value]
        self.return_history = []
        return self._get_obs(), {"portfolio_value": self.portfolio_value}

    def step(self, action: np.ndarray) -> Tuple[np.ndarray, float, bool, bool, dict]:
        target_weights = softmax_weights(np.asarray(action, dtype=np.float32))

        # Transaction cost proportional to portfolio turnover
        turnover = float(np.sum(np.abs(target_weights - self.weights)))
        cost_factor = max(0.0, 1.0 - self.transaction_cost * turnover)

        # Asset price relatives between t and t+1
        p_now = self.prices[self.current_step - 1]
        p_next = self.prices[self.current_step]
        asset_relatives = p_next / (p_now + 1e-8)
        all_relatives = np.append(asset_relatives, 1.0).astype(np.float32)  # CASH relative = 1.0

        gross_growth = float(np.dot(target_weights, all_relatives))
        net_growth = max(1e-6, gross_growth * cost_factor)
        log_ret = float(np.log(net_growth))

        # Update drifted weights at end of day
        drifted = target_weights * all_relatives
        self.weights = (drifted / (np.sum(drifted) + 1e-8)).astype(np.float32)
        self.portfolio_value *= net_growth

        self.equity_history.append(self.portfolio_value)
        self.return_history.append(log_ret)

        # Risk-adjusted reward: log return minus downside variance penalty
        downside_pen = self.risk_aversion * (min(0.0, log_ret) ** 2) * 15.0
        if len(self.return_history) >= 10:
            rolling_vol = float(np.std(self.return_history[-10:]))
            vol_pen = 0.05 * self.risk_aversion * rolling_vol
        else:
            vol_pen = 0.0
        reward = (log_ret - downside_pen - vol_pen) * 100.0

        self.current_step += 1
        terminated = self.current_step >= self.n_steps
        truncated = False

        info = {
            "portfolio_value": self.portfolio_value,
            "weights": self.weights.copy(),
            "log_return": log_ret,
            "turnover": turnover,
        }
        obs = self._get_obs() if not terminated else np.zeros(self.obs_dim, dtype=np.float32)
        return obs, float(reward), terminated, truncated, info
