import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from rl.federated import run_full_benchmark_training


if __name__ == "__main__":
    results = run_full_benchmark_training(
        federated_rounds=12,
        local_epochs=4,
        mu_proximal=0.05,
        window_size=10,
        seed=42,
    )
    print("\n=== FINANCIAL BENCHMARK SUMMARY (OUT-OF-SAMPLE TEST SET) ===")
    for method, m in results["metrics"].items():
        print(
            f"  {method:12s} | Annual Return: {m['annual_return']:+6.2f}% | "
            f"Sharpe Ratio: {m['sharpe_ratio']:5.2f} | Max Drawdown: {m['max_drawdown']:6.2f}%"
        )
    print("  Learned Fed+ Allocation (%):", json.dumps(results["allocation"]))
