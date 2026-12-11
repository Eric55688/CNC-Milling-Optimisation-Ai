"""輸出：Pareto 圖、路徑倍率圖、Markdown 報告。"""

import math

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

from .config import CLASS_ZH, CLASSES  # noqa: E402

for _name in ["Microsoft JhengHei", "Noto Sans CJK TC", "Noto Sans CJK JP", "PingFang TC"]:
    if any(_name in f.name for f in font_manager.fontManager.ttflist):
        plt.rcParams["font.sans-serif"] = [_name]
        break
plt.rcParams["axes.unicode_minus"] = False


def zh(c):
    return CLASS_ZH.get(c, c)


def plot_pareto(res, path):
    fig, ax = plt.subplots(figsize=(6.4, 4.4))
    if res.pareto:
        t = [s["time"] for s in res.pareto]
        r = [s["ra"] for s in res.pareto]
        d = [s["dim"] * 1000 for s in res.pareto]
        sc = ax.scatter(t, r, c=d, cmap="viridis", s=28)
        fig.colorbar(sc, ax=ax, label="尺寸誤差 (um)")
    ax.scatter([res.baseline["time"]], [res.baseline["ra"]], marker="s", s=70,
               facecolor="none", edgecolor="#5F5E5A", lw=1.5, label="原程式")
    ax.scatter([res.chosen["time"]], [res.chosen["ra"]], marker="*", s=220,
               color="#D85A30", label="選中的解")
    ax.axhline(res.command["ra"], color="#A32D2D", ls="--", lw=1, label="Ra 規格")
    ax.set_xlabel("加工時間 (s)")
    ax.set_ylabel("預測最差 Ra (um)")
    ax.legend(frameon=False, fontsize=9)
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def plot_path(segs, mult, path):
    fig, ax = plt.subplots(figsize=(7, 5.6))
    cmap = plt.get_cmap("RdYlGn")
    lo, hi = 0.6, 1.6
    for s in segs:
        xs, ys = zip(*_sample(s))
        if s.gcode == 0:
            ax.plot(xs, ys, color="#B4B2A9", lw=0.8, ls="--")
        else:
            m = mult.get(s.cls, 1.0)
            ax.plot(xs, ys, color=cmap((m - lo) / (hi - lo)), lw=2.6)
    sm = plt.cm.ScalarMappable(cmap=cmap, norm=plt.Normalize(lo, hi))
    fig.colorbar(sm, ax=ax, label="F 倍率（紅 = 降速，綠 = 加速）")
    ax.set_aspect("equal")
    ax.set_xlabel("X (mm)")
    ax.set_ylabel("Y (mm)")
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def _sample(s, n=24):
    if s.gcode in (0, 1):
        return [s.start, s.end]
    cx, cy = s.center
    a0 = math.atan2(s.start[1] - cy, s.start[0] - cx)
    sweep = s.length / s.radius * (1 if s.gcode == 3 else -1)
    return [(cx + s.radius * math.cos(a0 + sweep * k / n),
             cy + s.radius * math.sin(a0 + sweep * k / n)) for k in range(n + 1)]


def write_markdown(res, segs, path):
    from .agent import summary
    from .selector import MODES

    cut = [s for s in segs if s.gcode != 0]
    rows = []
    for c in CLASSES:
        g = [s for s in cut if s.cls == c]
        if not g:
            continue
        L = sum(s.length for s in g)
        f0 = sum(s.feed * s.length for s in g) / L
        f1 = sum(s.new_feed * s.length for s in g) / L
        rows.append(f"| {zh(c)} | {len(g)} | {L:.1f} | {f0:.0f} | {f1:.0f} | "
                    f"×{res.chosen['mult'].get(c, 1.0):.2f} |")
    text = [
        f"# 加工優化報告（{MODES[res.command['mode']]}）",
        "",
        "```",
        summary(res),
        "```",
        "",
        "## 各類路徑段",
        "",
        "| 類別 | 段數 | 總長 (mm) | 原 F | 新 F | 倍率 |",
        "|---|---|---|---|---|---|",
        *rows,
        "",
        f"Pareto 解共 {len(res.pareto)} 組。所有數值為模型預測，上機前請先模擬與空跑驗證。",
        "",
    ]
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(text))
    return path
