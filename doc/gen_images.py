# -*- coding: utf-8 -*-
"""Generate marketing charts/diagrams for the product introduction doc.

Outputs PNGs to doc/assets/img/. Deterministic; brand colours follow
src/constants/strawberry.ts (RP red / UR green / PD brown).
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch, Rectangle
from pathlib import Path

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei"]
plt.rcParams["font.family"] = "sans-serif"
plt.rcParams["axes.unicode_minus"] = False

OUT = Path(__file__).resolve().parent / "assets" / "img"
OUT.mkdir(parents=True, exist_ok=True)

RED = "#e5384f"
RED_D = "#c22b3d"
GREEN = "#5bb974"
GREEN_D = "#3f9a58"
BROWN = "#a67c52"
DARK = "#2b2f36"
GREY = "#7a8290"
LIGHT = "#f4f6f8"
BORDER = "#e3e7ec"
BLUE = "#3b82c4"
AMBER = "#e6a23c"
DPI = 170


def _box(ax, x, y, w, h, text, fc, ec, tc="white", fs=11, bold=True, pad=0.012):
    p = FancyBboxPatch(
        (x, y), w, h,
        boxstyle=f"round,pad={pad},rounding_size=0.018",
        linewidth=1.3, edgecolor=ec, facecolor=fc, zorder=2,
    )
    ax.add_patch(p)
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center",
            color=tc, fontsize=fs, fontweight="bold" if bold else "normal", zorder=3)


def _arrow(ax, x1, y1, x2, y2, color=GREY, lw=2.2):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>",
                                 mutation_scale=18, linewidth=lw, color=color, zorder=2))


def fig_architecture():
    fig, ax = plt.subplots(figsize=(10, 7))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    # three layers (bottom -> top): data / analysis / application
    layers = [
        (0.055, 0.30, "数据与模型层", "#eef3f0", GREEN_D,
         ["YOLOv8 检测模型", "相机标定", "历史数据集", "标定数据库"], GREEN),
        (0.375, 0.62, "智能分析层", "#fdf0f1", RED_D,
         ["果实目标检测", "成熟度分析", "单果估重", "产量预测", "历史回归预测"], RED),
        (0.695, 0.94, "应用与决策层", "#eef3fb", BLUE,
         ["Web 管理后台", "移动端 / 数据大屏", "第三方系统对接"], BLUE),
    ]
    for y0, y1, title, bg, tc, items, ic in layers:
        ax.add_patch(FancyBboxPatch((0.05, y0), 0.90, y1 - y0,
                                    boxstyle="round,pad=0.005,rounding_size=0.02",
                                    linewidth=0, facecolor=bg, zorder=1))
        ax.text(0.065, (y0 + y1) / 2, title, ha="left", va="center",
                color=tc, fontsize=13, fontweight="bold", zorder=3)
        n = len(items)
        gap = 0.018
        total_w = 0.62
        bw = (total_w - gap * (n - 1)) / n
        x0 = 0.24
        for i, item in enumerate(items):
            x = x0 + i * (bw + gap)
            _box(ax, x, (y0 + y1) / 2 - 0.052, bw, 0.104, item, ic, ic,
                 fs=11 if n <= 5 else 10.5)

    # upward data-flow arrows on the left
    _arrow(ax, 0.10, 0.34, 0.10, 0.355, color=GREY)
    _arrow(ax, 0.10, 0.655, 0.10, 0.675, color=GREY)

    fig.suptitle("系统架构：从图像采集到产量决策的一体化平台",
                 fontsize=15, fontweight="bold", color=DARK, y=0.985)
    fig.savefig(OUT / "architecture.png", dpi=DPI, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("OK architecture")


def fig_workflow():
    fig, ax = plt.subplots(figsize=(12, 3.1))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    steps = [
        ("01", "图像 / 视频采集", "巡检拍照、视频抽帧、批量导入", GREEN),
        ("02", "智能识别", "果实检测 · 分类 · 计数", RED),
        ("03", "分析与估重", "成熟度评分 · 单果估重", BLUE),
        ("04", "预测与决策", "产量预测 · 采收计划", AMBER),
    ]
    n = len(steps)
    gap = 0.035
    bw = (1 - 0.06 * 2 - gap * (n - 1)) / n
    y0, y1 = 0.30, 0.82
    for i, (num, title, sub, color) in enumerate(steps):
        x = 0.06 + i * (bw + gap)
        ax.add_patch(FancyBboxPatch((x, y0), bw, y1 - y0,
                                    boxstyle="round,pad=0.008,rounding_size=0.02",
                                    linewidth=1.4, edgecolor=color, facecolor="white", zorder=2))
        ax.text(x + bw / 2, y0 + 0.20, num, ha="center", va="center",
                fontsize=15, fontweight="bold", color=color, zorder=3)
        ax.text(x + bw / 2, y0 + 0.42, title, ha="center", va="center",
                fontsize=13.5, fontweight="bold", color=DARK, zorder=3)
        ax.text(x + bw / 2, y0 + 0.63, sub, ha="center", va="center",
                fontsize=10.5, color=GREY, zorder=3)
        if i < n - 1:
            _arrow(ax, x + bw + 0.004, (y0 + y1) / 2, x + bw + gap - 0.004, (y0 + y1) / 2,
                   color=color, lw=2.6)

    fig.savefig(OUT / "workflow.png", dpi=DPI, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("OK workflow")


def _fruit_panel(ax, x0, x1, y0, y1, with_boxes, title):
    ax.add_patch(FancyBboxPatch((x0, y0), x1 - x0, y1 - y0,
                                boxstyle="round,pad=0.008,rounding_size=0.015",
                                linewidth=1.4, edgecolor=BORDER, facecolor="#fbfcfd", zorder=1))
    ax.text(x0 + 0.03, y1 - 0.04, title, ha="left", va="top",
            fontsize=12, fontweight="bold", color=DARK, zorder=3)
    # stem line
    ax.plot([x0 + 0.04, x1 - 0.04], [y1 - 0.16, y1 - 0.16], color=GREEN, lw=2.4, zorder=2)

    fruits = [
        (0.16, RED, "成熟果"), (0.33, GREEN, "未熟果"), (0.50, RED, "成熟果"),
        (0.67, GREEN, "未熟果"), (0.84, RED, "成熟果"),
    ]
    r = 0.045
    cy = y0 + 0.34
    for fx, color, label in fruits:
        cx = x0 + (x1 - x0) * fx
        # peduncle (brown) above fruit
        ax.add_patch(Rectangle((cx - 0.008, cy + r - 0.006), 0.016, 0.05,
                               facecolor=BROWN, edgecolor="none", zorder=2))
        ax.add_patch(Circle((cx, cy), r, facecolor=color, edgecolor="none", zorder=3))
        if with_boxes:
            ax.add_patch(Rectangle((cx - r - 0.03, cy - r - 0.03), 2 * r + 0.06, 2 * r + 0.06,
                                   fill=False, edgecolor=color, linewidth=2.0, zorder=4))
            ax.text(cx, cy - r - 0.085, label, ha="center", va="top",
                    fontsize=9.5, color=color, fontweight="bold", zorder=4)


def fig_detection():
    fig, ax = plt.subplots(figsize=(11, 4.6))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    _fruit_panel(ax, 0.03, 0.52, 0.05, 0.80, False, "输入图像")
    _fruit_panel(ax, 0.55, 1.04, 0.05, 0.80, True, "识别结果")

    # summary strip under the result panel
    stats = ["成熟果 ×3", "未熟果 ×2", "果梗 ×2", "估重 ≈ 45 g", "成熟度 0.92"]
    colors = [RED, GREEN, BROWN, DARK, RED]
    sw = 0.155
    for i, (s, c) in enumerate(zip(stats, colors)):
        x = 0.55 + i * (sw + 0.02)
        _box(ax, x, 0.70, sw, 0.09, s, "white", c, tc=c, fs=10.5, pad=0.01)

    ax.text(0.53, 0.92, "", ha="center")
    fig.savefig(OUT / "detection.png", dpi=DPI, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("OK detection")


def fig_performance():
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.4))
    labels = ["精确率 P", "召回率 R", "F1 分数"]
    old = [0.183, 0.380, 0.247]
    new = [0.687, 0.679, 0.683]
    x = np.arange(len(labels))
    w = 0.36
    b1 = ax1.bar(x - w / 2, old, w, label="旧模型", color="#c9cfd6", edgecolor="none")
    b2 = ax1.bar(x + w / 2, new, w, label="新模型", color=RED, edgecolor="none")
    for bars in (b1, b2):
        for rect in bars:
            h = rect.get_height()
            ax1.text(rect.get_x() + rect.get_width() / 2, h + 0.012,
                     f"{h:.3f}", ha="center", va="bottom", fontsize=9.5, color=DARK)
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, fontsize=11)
    ax1.set_ylim(0, 0.82)
    ax1.set_ylabel("得分", fontsize=11)
    ax1.set_title("整体检测精度对比", fontsize=12.5, fontweight="bold", color=DARK)
    ax1.legend(frameon=False, fontsize=10)
    ax1.spines[["top", "right"]].set_visible(False)
    ax1.grid(axis="y", color=BORDER, linewidth=0.8, zorder=0)

    classes = ["成熟果", "未成熟果", "果梗"]
    vals = [0.853, 0.583, 0.505]
    colors = [RED, GREEN, BROWN]
    bars = ax2.barh(classes, vals, color=colors, edgecolor="none", height=0.5)
    for rect, v in zip(bars, vals):
        ax2.text(v + 0.015, rect.get_y() + rect.get_height() / 2, f"{v:.3f}",
                 ha="left", va="center", fontsize=10.5, color=DARK, fontweight="bold")
    ax2.set_xlim(0, 1.0)
    ax2.set_title("各类别识别 F1（新模型）", fontsize=12.5, fontweight="bold", color=DARK)
    ax2.spines[["top", "right"]].set_visible(False)
    ax2.grid(axis="x", color=BORDER, linewidth=0.8, zorder=0)
    ax2.tick_params(axis="y", labelsize=11)

    fig.suptitle("识别精度：新一代模型较上一代大幅提升", fontsize=13.5,
                 fontweight="bold", color=DARK, y=1.02)
    fig.tight_layout()
    fig.savefig(OUT / "performance.png", dpi=DPI, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("OK performance")


def fig_forecast():
    fig, ax = plt.subplots(figsize=(11.5, 4.6))
    rng = np.random.default_rng(42)
    hist_days = np.arange(0, 60)
    season = np.sin(2 * np.pi * hist_days / 365.25)
    hist = 100 + 60 * season + 0.3 * hist_days + rng.uniform(-4, 4, 60)

    fut_days = np.arange(60, 74)
    fseason = np.sin(2 * np.pi * fut_days / 365.25)
    fut = 100 + 60 * fseason + 0.3 * fut_days
    lower = fut - 7
    upper = fut + 7

    ax.plot(hist_days, hist, color=DARK, lw=2.2, label="历史实测产量")
    ax.plot(fut_days, fut, color=RED, lw=2.4, linestyle="--", label="预测产量")
    ax.fill_between(fut_days, lower, upper, color=RED, alpha=0.16, linewidth=0, label="预测置信区间")
    ax.axvline(60, color=GREY, lw=1.2, linestyle=":")
    ax.text(60, ax.get_ylim()[1], " 今天", fontsize=10, color=GREY, ha="left", va="top")

    ax.set_xlabel("日期", fontsize=11)
    ax.set_ylabel("日产量（kg）", fontsize=11)
    ax.set_title("产量预测：历史数据驱动，给出未来趋势与置信区间",
                 fontsize=13, fontweight="bold", color=DARK, pad=10)
    ax.legend(frameon=False, fontsize=10, loc="upper left")
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(color=BORDER, linewidth=0.8, zorder=0)

    fig.tight_layout()
    fig.savefig(OUT / "forecast.png", dpi=DPI, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("OK forecast")


if __name__ == "__main__":
    fig_architecture()
    fig_workflow()
    fig_detection()
    fig_performance()
    fig_forecast()
    print("ALL DONE")
