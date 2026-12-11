"""第 3 層：NSGA-II 多目標最佳化。

決策變數：每一類路徑段的 F 倍率（直線、圓弧、轉角……）
目標（皆最小化）：加工時間、最差 Ra、最大尺寸誤差
限制：預測不確定度不可過大、fz 不可超出訓練資料範圍（避免模型外插）
"""

import numpy as np
from pymoo.algorithms.moo.nsga2 import NSGA2
from pymoo.core.problem import ElementwiseProblem
from pymoo.optimize import minimize

from . import gcode, kinematics
from .config import CUT, MACHINE, OPT, TOOL
from .surrogate import segment_features


class Evaluator:
    """給一組倍率，回傳整支程式的時間、Ra、尺寸誤差與不確定度。"""

    def __init__(self, segs, model, tool=TOOL, cut=CUT):
        self.segs, self.model, self.tool, self.cut = segs, model, tool, cut
        self.cutsegs = [s for s in segs if s.gcode != 0]
        self.classes = sorted({s.cls for s in self.cutsegs},
                              key=lambda c: ["long_line", "short_line", "large_arc",
                                             "small_arc", "corner"].index(c))

    def feeds(self, mult):
        return [min(max(s.feed * mult.get(s.cls, 1.0), MACHINE["f_min"]), MACHINE["f_max"])
                for s in self.cutsegs]

    def evaluate(self, mult):
        f = self.feeds(mult)
        t_cut, t_rapid = kinematics.estimate_time(self.segs, f)
        X = segment_features(self.cutsegs, f, self.tool, self.cut)
        p = self.model.predict(X)
        return {
            "mult": dict(mult),
            "time": t_cut + t_rapid,
            "ra": float(p["ra"].max()),
            "dim": float(p["dim"].max()),
            "unc": float(p["ra_std"].max()),
            "extrap": float(self.model.extrapolation(X).max()),
            "seg_ra": p["ra"], "seg_dim": p["dim"],
        }

    def vec_to_mult(self, x):
        return {c: float(v) for c, v in zip(self.classes, x)}


class _Problem(ElementwiseProblem):
    def __init__(self, ev):
        self.ev = ev
        n = len(ev.classes)
        super().__init__(n_var=n, n_obj=3, n_ieq_constr=2,
                         xl=np.full(n, OPT["mult_low"]), xu=np.full(n, OPT["mult_high"]))

    def _evaluate(self, x, out, *args, **kwargs):
        r = self.ev.evaluate(self.ev.vec_to_mult(x))
        out["F"] = [r["time"], r["ra"], r["dim"]]
        out["G"] = [r["unc"] - OPT["unc_max"], r["extrap"] - 0.0]


def run_nsga2(ev, pop=None, gen=None, seed=None, verbose=False):
    """回傳 Pareto 解集合（list of dict），已依時間排序。"""
    res = minimize(_Problem(ev), NSGA2(pop_size=pop or OPT["pop"]),
                   ("n_gen", gen or OPT["gen"]), seed=seed or OPT["seed"], verbose=verbose)
    if res.X is None:          # 完全沒有可行解
        return []
    X = np.atleast_2d(res.X)
    sols = [ev.evaluate(ev.vec_to_mult(x)) for x in X]
    return sorted(sols, key=lambda r: r["time"])
