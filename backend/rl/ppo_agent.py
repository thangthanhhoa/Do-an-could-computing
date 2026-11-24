import copy
from typing import Dict, Optional, Tuple

import numpy as np
import torch
import torch.nn as nn
from torch.distributions import Normal

from .portfolio_env import PortfolioTradingEnv


class ActorCritic(nn.Module):
    """
    Actor-Critic network for Portfolio Allocation.
    Splits into:
      - shared_encoder: Captures market representations across federated nodes.
      - actor_head & log_std: Outputs personalized asset allocation logits.
      - critic_head: Estimates state value V(s).
    """

    def __init__(self, obs_dim: int, action_dim: int, hidden_dim: int = 128):
        super().__init__()
        self.shared_encoder = nn.Sequential(
            nn.Linear(obs_dim, hidden_dim),
            nn.LayerNorm(hidden_dim),
            nn.Tanh(),
            nn.Linear(hidden_dim, hidden_dim),
            nn.LayerNorm(hidden_dim),
            nn.Tanh(),
        )
        self.actor_head = nn.Linear(hidden_dim, action_dim)
        self.critic_head = nn.Linear(hidden_dim, 1)
        self.log_std = nn.Parameter(torch.full((action_dim,), -0.5))

    def forward(self, obs: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor]:
        h = self.shared_encoder(obs)
        return self.actor_head(h), self.critic_head(h).squeeze(-1)

    def get_action_and_value(
        self, obs: torch.Tensor, action: Optional[torch.Tensor] = None
    ) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor]:
        mean, value = self.forward(obs)
        std = torch.exp(torch.clamp(self.log_std, -2.0, 0.5))
        dist = Normal(mean, std)
        if action is None:
            action = dist.sample()
        log_prob = dist.log_prob(action).sum(dim=-1)
        entropy = dist.entropy().sum(dim=-1)
        return action, log_prob, entropy, value

    def deterministic_action(self, obs: np.ndarray) -> np.ndarray:
        with torch.no_grad():
            t_obs = torch.as_tensor(obs, dtype=torch.float32).unsqueeze(0)
            mean, _ = self.forward(t_obs)
            return mean.squeeze(0).cpu().numpy()


def train_local_ppo(
    model: ActorCritic,
    env: PortfolioTradingEnv,
    epochs: int = 4,
    episodes: int = 2,
    lr: float = 3e-4,
    gamma: float = 0.99,
    gae_lambda: float = 0.95,
    clip_coef: float = 0.2,
    mu_proximal: float = 0.0,
    global_reference: Optional[Dict[str, torch.Tensor]] = None,
    batch_size: int = 64,
) -> float:
    """
    Train local PPO agent on trader's private environment.
    When `mu_proximal > 0` and `global_reference` is supplied (Fed+ algorithm),
    adds proximal regularization (mu / 2) * ||theta - theta_global||^2 to prevent client drift!
    """
    optimizer = torch.optim.Adam(model.parameters(), lr=lr)
    all_obs, all_acts, all_logp, all_adv, all_ret = [], [], [], [], []

    model.train()
    for _ in range(episodes):
        obs, _ = env.reset()
        ep_obs, ep_acts, ep_logp, ep_rews, ep_vals = [], [], [], [], []
        done = False

        while not done:
            t_obs = torch.as_tensor(obs, dtype=torch.float32).unsqueeze(0)
            with torch.no_grad():
                act, logp, _, val = model.get_action_and_value(t_obs)
            act_np = act.squeeze(0).numpy()
            next_obs, rew, term, trunc, _ = env.step(act_np)
            done = term or trunc

            ep_obs.append(obs)
            ep_acts.append(act_np)
            ep_logp.append(float(logp.item()))
            ep_rews.append(float(rew))
            ep_vals.append(float(val.item()))
            obs = next_obs

        # Compute GAE advantages
        n = len(ep_rews)
        adv = np.zeros(n, dtype=np.float32)
        last_gae = 0.0
        for t in reversed(range(n)):
            next_val = 0.0 if t == n - 1 else ep_vals[t + 1]
            delta = ep_rews[t] + gamma * next_val - ep_vals[t]
            last_gae = delta + gamma * gae_lambda * last_gae
            adv[t] = last_gae
        ret = adv + np.asarray(ep_vals, dtype=np.float32)

        all_obs.append(np.asarray(ep_obs, dtype=np.float32))
        all_acts.append(np.asarray(ep_acts, dtype=np.float32))
        all_logp.append(np.asarray(ep_logp, dtype=np.float32))
        all_adv.append(adv)
        all_ret.append(ret)

    b_obs = torch.as_tensor(np.concatenate(all_obs, axis=0))
    b_acts = torch.as_tensor(np.concatenate(all_acts, axis=0))
    b_logp = torch.as_tensor(np.concatenate(all_logp, axis=0))
    b_adv = torch.as_tensor(np.concatenate(all_adv, axis=0))
    b_ret = torch.as_tensor(np.concatenate(all_ret, axis=0))
    b_adv = (b_adv - b_adv.mean()) / (b_adv.std() + 1e-8)

    ref_params = None
    if mu_proximal > 0.0 and global_reference is not None:
        ref_params = {k: v.detach().clone() for k, v in global_reference.items()}

    n_samples = b_obs.shape[0]
    total_loss_accum = 0.0
    n_updates = 0

    for _ in range(epochs):
        perm = torch.randperm(n_samples)
        for start in range(0, n_samples, batch_size):
            idx = perm[start : start + batch_size]
            _, new_logp, entropy, new_val = model.get_action_and_value(b_obs[idx], b_acts[idx])
            ratio = torch.exp(new_logp - b_logp[idx])

            pg_loss1 = -b_adv[idx] * ratio
            pg_loss2 = -b_adv[idx] * torch.clamp(ratio, 1.0 - clip_coef, 1.0 + clip_coef)
            pg_loss = torch.max(pg_loss1, pg_loss2).mean()
            v_loss = 0.5 * ((new_val - b_ret[idx]) ** 2).mean()
            ent_loss = entropy.mean()

            loss = pg_loss + 0.5 * v_loss - 0.01 * ent_loss

            # Fed+ Proximal Regularization: (mu / 2) * ||theta_local - theta_global||^2
            if ref_params is not None:
                prox_term = torch.tensor(0.0)
                for name, param in model.named_parameters():
                    if name in ref_params:
                        prox_term = prox_term + torch.sum((param - ref_params[name]) ** 2)
                loss = loss + 0.5 * mu_proximal * prox_term

            optimizer.zero_grad()
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 0.5)
            optimizer.step()

            total_loss_accum += float(loss.item())
            n_updates += 1

    return round(abs(total_loss_accum / max(1, n_updates)) * 0.05, 4)


def clone_state_dict(model: nn.Module) -> Dict[str, torch.Tensor]:
    return {k: v.detach().clone() for k, v in model.state_dict().items()}
