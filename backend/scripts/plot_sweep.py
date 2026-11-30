import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(BACKEND_DIR, "results", "sweep")

df = pd.read_csv(os.path.join(OUT, "sweep_raw.csv"))

fed_plus = df[df["method"] == "fed_plus"]
mus = sorted(fed_plus["mu"].unique())
n_seeds = fed_plus["seed"].nunique()

# Các phương pháp không dùng mu: lấy từ các lần chạy có mu đầu tiên của mỗi seed
baselines = df[(~df["method"].isin(["fed_plus", "fed_plus_personalized"])) & (df["mu"] == mus[0])]

BASELINE_STYLE = {
    "fed_avg": ("FedAvg", "#06b6d4"),
    "centralized": ("Tập trung", "#10b981"),
    "local_only": ("Cục bộ", "#64748b"),
    "sp500_bh": ("S&P 500 (mua và giữ)", "#f59e0b"),
}
PANELS = [
    ("sharpe_ratio", "Sharpe Ratio"),
    ("annual_return", "Lợi nhuận năm (%)"),
]

fig, axes = plt.subplots(1, 2, figsize=(11, 4.4), dpi=150)
positions = list(range(len(mus)))

for ax, (col, title) in zip(axes, PANELS):
    stats = fed_plus.groupby("mu")[col].agg(["mean", "std"]).reindex(mus)
    ax.errorbar(
        positions,
        stats["mean"],
        yerr=stats["std"].fillna(0),
        marker="o",
        capsize=4,
        linewidth=2.2,
        color="#4f46e5",
        label="Fed+ (trung bình ± độ lệch chuẩn)",
    )
    for method, (label, color) in BASELINE_STYLE.items():
        sub = baselines[baselines["method"] == method]
        if sub.empty:
            continue
        value = sub[col].mean()
        ax.axhline(value, linestyle="--", linewidth=1.5, color=color, label=f"{label} ({value:.2f})")

    ax.set_xticks(positions)
    ax.set_xticklabels([f"{m:g}" for m in mus])
    ax.set_xlabel("μ (hệ số proximal)")
    ax.set_ylabel(title)
    ax.set_title(f"{title} theo μ")
    ax.grid(True, alpha=0.25)
    ax.legend(fontsize=7, loc="best")

fig.suptitle(f"Quét tham số μ của Fed+ ({n_seeds} seed, giai đoạn kiểm tra ngoài mẫu)", fontsize=11)
fig.tight_layout()

out_path = os.path.join(OUT, "sharpe_vs_mu.png")
fig.savefig(out_path)
print(f"Đã lưu biểu đồ: {out_path}")