"""依使用者選的模式，從 Pareto 解集合中挑一個解；並評定加工優劣。"""

import numpy as np

MODES = {
    "time": "時間優先",
    "surface": "表面精度優先",
    "dimension": "尺寸精度優先",
    "balanced": "折衷平衡",
}


def grade(ra, dim, spec):
    """以 Ra 為主要指標評定等級。"""
    if ra > spec["ra"] or dim > spec["tol"]:
        return "不良"
    return "優" if ra <= 0.7 * spec["ra"] and dim <= 0.7 * spec["tol"] else "合格"


def select(solutions, mode, spec, baseline):
    """回傳 (選中的解, 說明文字)。"""
    if not solutions:
        return baseline, "最佳化沒有找到滿足不確定度限制的解，維持原程式。"
    ok = [s for s in solutions if s["ra"] <= spec["ra"] and s["dim"] <= spec["tol"]]
    if not ok:
        best = min(solutions, key=lambda s: _violation(s, spec))
        return best, "沒有解能同時滿足 Ra 與尺寸規格，選出超規幅度最小的解，建議調整切深或刀具。"

    t_cap = baseline["time"] * spec["time_budget"]
    if mode == "time":
        return min(ok, key=lambda s: s["time"]), "在符合規格的解中選加工時間最短者。"
    if mode in ("surface", "dimension"):
        pool = [s for s in ok if s["time"] <= t_cap] or ok
        key = "ra" if mode == "surface" else "dim"
        return min(pool, key=lambda s: s[key]), (
            f"在時間不超過原始 {spec['time_budget']:.0%} 的解中選"
            f"{'Ra' if key == 'ra' else '尺寸誤差'}最小者。")
    return _knee(ok), "選 Pareto 前緣上最接近理想點的折衷解（knee point）。"


def _violation(s, spec):
    return max(s["ra"] / spec["ra"] - 1, 0) + max(s["dim"] / spec["tol"] - 1, 0)


def _knee(sols):
    F = np.array([[s["time"], s["ra"], s["dim"]] for s in sols])
    span = np.maximum(F.max(0) - F.min(0), 1e-12)
    N = (F - F.min(0)) / span
    return sols[int(np.argmin(np.linalg.norm(N, axis=1)))]
