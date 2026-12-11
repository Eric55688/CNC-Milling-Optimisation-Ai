"""加工時間估算：梯形速度曲線 + 轉角限速 + 圓弧向心加速度限制。"""

import math

from .config import MACHINE


def estimate_time(segs, feeds=None):
    """回傳 (切削時間 s, 快速移動時間 s)。feeds：每個切削段的 F，None 用原始 F。"""
    a = MACHINE["accel"]
    cut = [s for s in segs if s.gcode != 0]
    if not cut:
        return 0.0, 0.0
    if feeds is None:
        feeds = [s.feed for s in cut]

    vmax = []
    for s, f in zip(cut, feeds):
        v = f / 60.0
        if s.gcode in (2, 3):
            v = min(v, math.sqrt(a * s.radius))
        vmax.append(max(v, 1e-3))

    n = len(cut)
    vj = [0.0] * (n + 1)
    for i in range(1, n):
        prev, cur = cut[i - 1], cut[i]
        if prev.end != cur.start:
            continue
        th = math.radians(cur.turn_deg)
        if th < 1e-6:
            lim = float("inf")
        elif th > math.pi - 1e-6:
            lim = 0.0
        else:
            sh = math.sin(th / 2)
            lim = math.sqrt(a * MACHINE["junction_dev"] * sh / (1 - sh))
        vj[i] = min(lim, vmax[i - 1], vmax[i])

    for i in range(n):
        vj[i + 1] = min(vj[i + 1], math.sqrt(vj[i] ** 2 + 2 * a * cut[i].length))
    for i in range(n - 1, -1, -1):
        vj[i] = min(vj[i], math.sqrt(vj[i + 1] ** 2 + 2 * a * cut[i].length))

    t_cut = sum(_trapezoid(c.length, vj[i], vj[i + 1], vmax[i], a) for i, c in enumerate(cut))
    t_rapid = sum(s.length for s in segs if s.gcode == 0) / (MACHINE["rapid"] / 60.0)
    return t_cut, t_rapid


def _trapezoid(L, v0, v1, vm, a):
    if L <= 0:
        return 0.0
    d_acc = max(vm ** 2 - v0 ** 2, 0) / (2 * a)
    d_dec = max(vm ** 2 - v1 ** 2, 0) / (2 * a)
    if d_acc + d_dec <= L:
        return (vm - v0) / a + (vm - v1) / a + (L - d_acc - d_dec) / vm
    vp = math.sqrt((2 * a * L + v0 ** 2 + v1 ** 2) / 2)
    return (vp - v0) / a + (vp - v1) / a
