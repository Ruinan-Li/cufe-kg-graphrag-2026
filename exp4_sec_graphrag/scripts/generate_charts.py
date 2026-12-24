"""Generate high-resolution Chinese publication-quality charts for Experiment 4 PDF report."""
import json
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

plt.rcParams["font.sans-serif"] = ["Noto Sans CJK SC", "WenQuanYi Zen Hei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "screenshots"
OUT.mkdir(parents=True, exist_ok=True)


def make_kg_scale_chart():
    st = json.loads((ROOT / "data" / "processed" / "sec_kg_stats.json").read_text(encoding="utf-8"))
    nb = st["node_breakdown"]
    eb = st["edge_breakdown"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.4, 4.0), dpi=240)
    nk, nv = list(nb.keys()), list(nb.values())
    y1 = np.arange(len(nk))
    bars1 = ax1.barh(y1, nv, color=["#dc2626", "#d97706", "#2563eb", "#0d9488", "#7c3aed", "#059669"], height=0.58)
    ax1.set_yticks(y1)
    ax1.set_yticklabels(nk, fontsize=9)
    ax1.invert_yaxis()
    ax1.set_xlim(0, max(nv) * 1.24)
    ax1.set_title(f"6 类实体节点分布（共 {st['live_node_count']:,} 个）", fontsize=10.5, fontweight="bold")
    for b, v in zip(bars1, nv):
        ax1.text(v + 35, b.get_y() + b.get_height() / 2, f"{v:,}", va="center", fontsize=8.8, fontweight="bold")
    ax1.grid(axis="x", linestyle="--", alpha=0.35)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    ek, ev = list(eb.keys()), list(eb.values())
    y2 = np.arange(len(ek))
    bars2 = ax2.barh(y2, ev, color=["#ea580c", "#2563eb", "#0d9488", "#7c3aed", "#059669", "#db2777"], height=0.58)
    ax2.set_yticks(y2)
    ax2.set_yticklabels(ek, fontsize=8.8)
    ax2.invert_yaxis()
    ax2.set_xlim(0, max(ev) * 1.24)
    ax2.set_title(f"6 类语义关系分布（共 {st['live_edge_count']:,} 条）", fontsize=10.5, fontweight="bold")
    for b, v in zip(bars2, ev):
        ax2.text(v + 55, b.get_y() + b.get_height() / 2, f"{v:,}", va="center", fontsize=8.8, fontweight="bold")
    ax2.grid(axis="x", linestyle="--", alpha=0.35)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    plt.tight_layout()
    plt.savefig(OUT / "chart1_sec_kg_scale.png", dpi=240)
    plt.close()


def make_3way_chart():
    df = pd.read_csv(ROOT / "data" / "eval" / "comparison_50_summary.csv")
    dims = ["正确性", "完整性", "证据支持", "关联分析"]
    x = np.arange(len(dims))
    w = 0.25
    colors = ["#4f8cf7", "#5cc281", "#f08c4b"]  # Matches Slide 15 color palette!

    fig, ax = plt.subplots(figsize=(8.8, 4.4), dpi=240)
    for i, (_, row) in enumerate(df.iterrows()):
        vals = [row[d] for d in dims]
        bars = ax.bar(x + (i - 1) * w, vals, w, label=row["method"], color=colors[i], edgecolor="white", linewidth=0.8)
        for b, v in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, v + 1.5, f"{v:.1f}", ha="center", va="bottom", fontsize=8.6, fontweight="bold")

    ax.set_ylim(0, 114)
    ax.set_xticks(x)
    ax.set_xticklabels(dims, fontsize=10.5, fontweight="bold")
    ax.set_ylabel("综合评测得分 (0-100)", fontsize=10)
    ax.set_title("50 题网络安全测试集三方基线对比：直接 LLM vs 文本 RAG vs SecGraphRAG", fontsize=11.5, fontweight="bold", pad=12)
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.10), ncol=3, fontsize=9)
    plt.tight_layout()
    plt.savefig(OUT / "chart2_3way_comparison.png", dpi=240, bbox_inches="tight")
    plt.close()


def make_analytics_chart():
    snap = json.loads((ROOT / "data" / "processed" / "analytics_snapshot.json").read_text(encoding="utf-8"))
    top_w = snap["centrality"]["top_weaknesses"][:7]
    comms = snap["communities"]["top_communities"][:6]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.4, 4.0), dpi=240)
    wk = [w["id"] for w in top_w]
    wpr = [w["pagerank"] * 1000 for w in top_w]
    y1 = np.arange(len(wk))
    b1 = ax1.barh(y1, wpr, color="#d97706", height=0.58)
    ax1.set_yticks(y1)
    ax1.set_yticklabels(wk, fontsize=9)
    ax1.invert_yaxis()
    ax1.set_xlim(0, max(wpr) * 1.25)
    ax1.set_xlabel("PageRank 中心性 (×0.001)", fontsize=9.2)
    ax1.set_title("高频根因弱点 CWE PageRank 中心性 Top 7", fontsize=10.2, fontweight="bold")
    for b, v, w in zip(b1, wpr, top_w):
        ax1.text(v + 0.15, b.get_y() + b.get_height() / 2, f"{v:.2f} (度={w['degree']})", va="center", fontsize=8.2)
    ax1.grid(axis="x", linestyle="--", alpha=0.35)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    ck = [f"{c['community_id']}\n{c['top_vendors'][0] if c['top_vendors'] else ''}" for c in comms]
    cv = [c["vuln_count"] for c in comms]
    b2 = ax2.bar(ck, cv, color="#1e40af", width=0.56)
    for b, v in zip(b2, cv):
        ax2.text(b.get_x() + b.get_width() / 2, v + 5, str(v), ha="center", fontsize=8.8, fontweight="bold")
    ax2.set_ylim(0, max(cv) * 1.22)
    ax2.set_ylabel("社区包含漏洞节点数", fontsize=9.2)
    ax2.set_title(f"Louvain 风险社区 Top 6 (Modularity={snap['communities']['modularity']})", fontsize=10.2, fontweight="bold")
    ax2.tick_params(axis="x", labelsize=8.3)
    ax2.grid(axis="y", linestyle="--", alpha=0.35)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    plt.tight_layout()
    plt.savefig(OUT / "chart3_centrality_communities.png", dpi=240)
    plt.close()


if __name__ == "__main__":
    make_kg_scale_chart()
    make_analytics_chart()
    if (ROOT / "data" / "eval" / "comparison_50_summary.csv").exists():
        make_3way_chart()
    print("Experiment 4 charts generated!")
