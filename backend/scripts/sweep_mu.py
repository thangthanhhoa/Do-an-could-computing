import os
import sys
import time

import pandas as pd

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND_DIR)

from rl.federated import run_full_benchmark_training  # noqa: E402

args = [a for a in sys.argv[1:] if not a.startswith("--")]
QUICK = "--quick" in sys.argv
OUT = args[0] if args else os.path.join(BACKEND_DIR, "results", "sweep")
os.makedirs(OUT, exist_ok=True)

MUS = [0.0, 0.05] if QUICK else [0.0, 0.01, 0.05, 0.1, 0.5]
SEEDS = [42] if QUICK else [42, 43, 44]
ROUNDS, EPOCHS, WINDOW = 12, 4, 10  # giữ đúng như train_fedplus.py

rows = []
raw_csv = os.path.join(OUT, "sweep_raw.csv")

for seed in SEEDS:
    for mu in MUS:
        t0 = time.time()
        res = run_full_benchmark_training(
            federated_rounds=ROUNDS,
            local_epochs=EPOCHS,
            mu_proximal=mu,
            window_size=WINDOW,
            seed=seed,
        )
        for method, m in res["metrics"].items():
            rows.append({"seed": seed, "mu": mu, "method": method, **m})
        fp = res["metrics"]["fed_plus"]
        fa = res["metrics"]["fed_avg"]
        print(
            f"seed={seed} mu={mu:<5} | Fed+ Sharpe={fp['sharpe_ratio']:.2f} "
            f"Ret={fp['annual_return']:.2f}% | FedAvg Sharpe={fa['sharpe_ratio']:.2f} "
            f"Ret={fa['annual_return']:.2f}% | {time.time() - t0:.0f}s",
            flush=True,
        )
        # Ghi sau mỗi lần chạy để lỡ dừng giữa chừng vẫn còn dữ liệu
        pd.DataFrame(rows).to_csv(raw_csv, index=False)

df = pd.DataFrame(rows)

# Fed+ phụ thuộc mu -> gom theo (method, mu).
# Các phương pháp còn lại không dùng mu -> lấy từ lần chạy có mu đầu tiên của mỗi seed.
mu_dep = df[df["method"].isin(["fed_plus", "fed_plus_personalized"])]
mu_free = df[(~df["method"].isin(["fed_plus", "fed_plus_personalized"])) & (df["mu"] == MUS[0])]

cols = ["annual_return", "sharpe_ratio", "max_drawdown"]
s1 = mu_dep.groupby(["method", "mu"])[cols].agg(["mean", "std"]).round(2)
s2 = mu_free.groupby("method")[cols].agg(["mean", "std"]).round(2)

s1.to_csv(os.path.join(OUT, "summary_fedplus_by_mu.csv"))
s2.to_csv(os.path.join(OUT, "summary_other_methods.csv"))

print("\n=== Fed+ theo mu (mean, std qua các seed) ===")
print(s1.to_string())
print("\n=== Các phương pháp khác (mean, std qua các seed) ===")
print(s2.to_string())
print(f"\nĐã lưu kết quả vào: {OUT}")