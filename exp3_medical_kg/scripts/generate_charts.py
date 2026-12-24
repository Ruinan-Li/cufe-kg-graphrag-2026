"""Generate high-resolution Chinese publication-quality charts for Experiment 3 PDF report."""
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


def make_ner_chart():
    df = pd.read_csv(ROOT / "data" / "kg" / "ner_evaluation.csv")
    labels = ["Rule-Naive\n(基础词典)", "LLM-NER\n(本地Qwen2.5)", "Rule-Improved\n(最长匹配+规范化)", "Hybrid\n(规则+大模型融合)"]
    order = [0, 2, 1, 3]
    df = df.iloc[order].reset_index(drop=True)

    x = np.arange(len(labels))
    w = 0.25
    fig, ax = plt.subplots(figsize=(8.6, 4.4), dpi=240)
    b1 = ax.bar(x - w, df["Precision"] * 100, w, label="精确率 Precision (%)", color="#3b82f6", edgecolor="white")
    b2 = ax.bar(x, df["Recall"] * 100, w, label="召回率 Recall (%)", color="#10b981", edgecolor="white")
    b3 = ax.bar(x + w, df["F1"] * 100, w, label="F1 值 (%)", color="#f97316", edgecolor="white")

    for bars in [b1, b2, b3]:
        for bar in bars:
            h = bar.get_height()
            ax.text(bar.get_x() + bar.get_width() / 2, h + 1.5, f"{h:.1f}%", ha="center", va="bottom", fontsize=8.5, fontweight="bold")

    ax.set_ylim(0, 115)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=9.5)
    ax.set_ylabel("评测指标 (%)", fontsize=10)
    ax.set_title("40 条医疗问答语料上 4 种实体抽取（NER）方法对比评测", fontsize=12, fontweight="bold", pad=12)
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(frameon=False, loc="upper left", ncol=3, fontsize=9)
    plt.tight_layout()
    plt.savefig(OUT / "chart1_ner_comparison.png", dpi=240)
    plt.close()


def make_quality_chart():
    qrep = json.loads((ROOT / "data" / "kg" / "kg_quality_report.json").read_text(encoding="utf-8"))
    qs = qrep["quality_scores"]
    dims = [
        ("结构完整性 S\n(权重0.15)", qs["S_structure"]),
        ("证据充分性 C\n(权重0.15)", qs["C_evidence"]),
        ("规范化程度 N\n(权重0.20)", qs["N_normalization"]),
        ("关系准确率 R\n(权重0.25)", qs["R_relation_accuracy"]),
        ("来源可追溯 T\n(权重0.15)", qs["T_traceability"]),
        ("领域覆盖度 V\n(权重0.10)", qs["V_coverage"]),
    ]
    labels = [d[0] for d in dims]
    vals = [d[1] for d in dims]

    fig = plt.figure(figsize=(9.2, 4.3), dpi=240)
    # Left: Radar
    ax1 = fig.add_subplot(121, polar=True)
    angles = np.linspace(0, 2 * np.pi, len(dims), endpoint=False).tolist()
    vals_loop = vals + vals[:1]
    angles_loop = angles + angles[:1]
    ax1.plot(angles_loop, vals_loop, color="#1e40af", linewidth=2.2)
    ax1.fill(angles_loop, vals_loop, color="#3b82f6", alpha=0.22)
    ax1.set_xticks(angles)
    ax1.set_xticklabels(["结构 S", "证据 C", "规范 N", "关系 R", "溯源 T", "覆盖 V"], fontsize=9.5)
    ax1.set_ylim(0, 105)
    ax1.set_title(f"六维质量雷达图 (综合 Q = {qs['Q_composite']:.2f})", fontsize=10.5, fontweight="bold", pad=14)

    # Right: Horizontal bar
    ax2 = fig.add_subplot(122)
    y = np.arange(len(dims))
    colors = ["#2563eb", "#0ea5e9", "#10b981", "#f59e0b", "#6366f1", "#ec4899"]
    bars = ax2.barh(y, vals, color=colors, height=0.58)
    ax2.set_yticks(y)
    ax2.set_yticklabels([d[0].replace("\n", " ") for d in dims], fontsize=8.8)
    ax2.invert_yaxis()
    ax2.set_xlim(0, 118)
    ax2.set_xlabel("维度得分 (0-100)", fontsize=9.5)
    ax2.set_title("各维度得分明细（TuGraph medical_kg_2026）", fontsize=10.5, fontweight="bold", pad=10)
    for bar, v in zip(bars, vals):
        ax2.text(v + 1.5, bar.get_y() + bar.get_height() / 2, f"{v:.2f}", va="center", fontsize=8.8, fontweight="bold")
    ax2.grid(axis="x", linestyle="--", alpha=0.35)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)
    plt.tight_layout()
    plt.savefig(OUT / "chart2_quality_radar.png", dpi=240)
    plt.close()


def make_ablation_chart():
    df = pd.read_csv(ROOT / "data" / "eval" / "ablation_summary.csv")
    labels = [
        "Baseline-1\n无Schema零样本",
        "Baseline-2\n基础静态Schema",
        "Variant-3\n动态Schema+FewShot",
        "Full System\nSchema+链接+安全+自修复",
    ]
    x = np.arange(len(df))
    w = 0.19
    fig, ax = plt.subplots(figsize=(9.2, 4.5), dpi=240)
    m1 = ax.bar(x - 1.5 * w, df["in_scope_exec_rate_%"], w, label="查询可执行率 (%)", color="#3b82f6")
    m2 = ax.bar(x - 0.5 * w, df["in_scope_accuracy_%"], w, label="域内查询准确率 (%)", color="#10b981")
    m3 = ax.bar(x + 0.5 * w, df["evidence_trace_rate_%"], w, label="证据溯源返回率 (%)", color="#f59e0b")
    m4 = ax.bar(x + 1.5 * w, df["overall_accuracy_%"], w, label="综合准确率含拒答 (%)", color="#ef4444")

    for bars in [m1, m2, m3, m4]:
        for bar in bars:
            h = bar.get_height()
            ax.text(bar.get_x() + bar.get_width() / 2, h + 1.2, f"{h:.0f}%", ha="center", va="bottom", fontsize=7.8, fontweight="bold")

    ax.set_ylim(0, 118)
    ax.set_xticks(x)
    ax.set_xticklabels(labels[:len(df)], fontsize=9.2)
    ax.set_ylabel("指标百分比 (%)", fontsize=10)
    ax.set_title("Text2Cypher 30 题测试集四组消融与基线对比实验", fontsize=12, fontweight="bold", pad=12)
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(frameon=False, loc="upper left", ncol=2, fontsize=8.8)
    plt.tight_layout()
    plt.savefig(OUT / "chart3_text2cypher_ablation.png", dpi=240)
    plt.close()


def make_kg_dist_chart():
    qrep = json.loads((ROOT / "data" / "kg" / "kg_quality_report.json").read_text(encoding="utf-8"))
    nd = qrep["node_distribution"]
    ed = qrep["edge_distribution"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.0, 3.8), dpi=240)
    nk, nv = list(nd.keys()), list(nd.values())
    b1 = ax1.bar(nk, nv, color=["#2563eb", "#0ea5e9", "#10b981", "#f59e0b", "#8b5cf6"][:len(nk)], width=0.55)
    for b, v in zip(b1, nv):
        ax1.text(b.get_x() + b.get_width() / 2, v + 0.8, str(v), ha="center", fontsize=9, fontweight="bold")
    ax1.set_title(f"5 类实体节点分布（共 {qrep['node_count']} 个）", fontsize=10.5, fontweight="bold")
    ax1.set_ylim(0, max(nv) * 1.2)
    ax1.grid(axis="y", linestyle="--", alpha=0.35)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    ek, ev = list(ed.keys()), list(ed.values())
    b2 = ax2.bar(ek, ev, color=["#0d9488", "#2563eb", "#d97706", "#7c3aed"][:len(ek)], width=0.52)
    for b, v in zip(b2, ev):
        ax2.text(b.get_x() + b.get_width() / 2, v + 1.2, str(v), ha="center", fontsize=9, fontweight="bold")
    ax2.set_title(f"4 类语义关系分布（共 {qrep['edge_count']} 条）", fontsize=10.5, fontweight="bold")
    ax2.set_ylim(0, max(ev) * 1.2)
    ax2.tick_params(axis="x", labelsize=8.5)
    ax2.grid(axis="y", linestyle="--", alpha=0.35)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    plt.tight_layout()
    plt.savefig(OUT / "chart4_kg_distribution.png", dpi=240)
    plt.close()


if __name__ == "__main__":
    make_ner_chart()
    make_quality_chart()
    make_kg_dist_chart()
    if (ROOT / "data" / "eval" / "ablation_summary.csv").exists():
        make_ablation_chart()
    print("Experiment 3 charts generated!")
