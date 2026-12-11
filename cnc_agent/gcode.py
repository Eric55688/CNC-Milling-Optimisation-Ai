"""第 0 層：2D G-code 解析、幾何特徵、路徑段分類、F 改寫與安全驗證。"""

import math
import re
from dataclasses import dataclass

from .config import CLASSIFY, MACHINE, TOOL

WORD = re.compile(r"([A-Z])\s*([-+]?\d*\.?\d+)")
F_WORD = re.compile(r"F\s*[-+]?\d*\.?\d+", re.I)


@dataclass
class Segment:
    line_no: int                  # 原始程式行號（0 起算）
    gcode: int                    # 0/1/2/3
    start: tuple
    end: tuple
    feed: float                   # 原始 F (mm/min)
    spindle: float                # S (rpm)
    center: tuple = None
    radius: float = 0.0
    length: float = 0.0
    tan_in: tuple = (1.0, 0.0)
    tan_out: tuple = (1.0, 0.0)
    turn_deg: float = 0.0         # 與前一切削段的轉角
    cls: str = ""
    corner_zone: bool = False
    inserted: bool = False        # 切分產生的新單節
    new_feed: float = 0.0

    @property
    def curvature(self):
        return 1.0 / self.radius if self.gcode in (2, 3) and self.radius > 0 else 0.0


# ---------------------------------------------------------------- 解析
def strip_comment(line):
    return re.sub(r"\(.*?\)", "", line).split(";")[0].upper()


def parse(lines):
    segs, pos = [], (0.0, 0.0)
    modal_g, feed, absolute, spindle = 0, 0.0, True, TOOL["spindle"]
    for i, raw in enumerate(lines):
        words = WORD.findall(strip_comment(raw))
        if not words:
            continue
        w, gs = {}, []
        for k, v in words:
            (gs.append(int(float(v))) if k == "G" else w.__setitem__(k, float(v)))
        for g in gs:
            if g in (0, 1, 2, 3):
                modal_g = g
            elif g == 90:
                absolute = True
            elif g == 91:
                absolute = False
        if "F" in w:
            feed = w["F"]
        if "S" in w:
            spindle = w["S"]
        if "X" not in w and "Y" not in w:
            continue
        end = ((w.get("X", pos[0]), w.get("Y", pos[1])) if absolute
               else (pos[0] + w.get("X", 0.0), pos[1] + w.get("Y", 0.0)))
        s = Segment(i, modal_g, pos, end, feed, spindle)
        if modal_g in (2, 3):
            s.center = _arc_center(pos, end, w, modal_g)
        segs.append(s)
        pos = end
    return segs


def _arc_center(p0, p1, w, g):
    if "I" in w or "J" in w:
        return (p0[0] + w.get("I", 0.0), p0[1] + w.get("J", 0.0))
    r = w["R"]
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    d = math.hypot(dx, dy)
    h = math.sqrt(max(r * r - (d / 2) ** 2, 0.0))
    mx, my = (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2
    sign = 1 if (g == 3) == (r > 0) else -1
    return (mx + sign * h * (-dy / d), my + sign * h * (dx / d))


# ---------------------------------------------------------------- 幾何
def _unit(v):
    n = math.hypot(*v)
    return (v[0] / n, v[1] / n) if n > 1e-12 else (1.0, 0.0)


def compute_geometry(segs):
    for s in segs:
        if s.gcode in (0, 1):
            d = (s.end[0] - s.start[0], s.end[1] - s.start[1])
            s.length = math.hypot(*d)
            s.tan_in = s.tan_out = _unit(d)
        else:
            cx, cy = s.center
            s.radius = math.hypot(s.start[0] - cx, s.start[1] - cy)
            a0 = math.atan2(s.start[1] - cy, s.start[0] - cx)
            a1 = math.atan2(s.end[1] - cy, s.end[0] - cx)
            ccw = s.gcode == 3
            sweep = (a1 - a0) % (2 * math.pi) if ccw else (a0 - a1) % (2 * math.pi)
            sweep = sweep or 2 * math.pi
            s.length = s.radius * sweep
            k = 1 if ccw else -1
            s.tan_in = (-k * math.sin(a0), k * math.cos(a0))
            s.tan_out = (-k * math.sin(a1), k * math.cos(a1))
    prev = None
    for s in segs:
        if s.gcode == 0:
            prev = None
            continue
        if prev is not None:
            dot = prev.tan_out[0] * s.tan_in[0] + prev.tan_out[1] * s.tan_in[1]
            s.turn_deg = math.degrees(math.acos(max(-1.0, min(1.0, dot))))
        prev = s


def split_corners(segs):
    """尖角前後的直線切出 corner_zone 長度的轉角區段。"""
    thr, zone = CLASSIFY["corner_deg"], CLASSIFY["corner_zone"]
    out = []
    for k, s in enumerate(segs):
        if s.gcode != 1:
            out.append(s)
            continue
        nxt = segs[k + 1] if k + 1 < len(segs) else None
        sharp_in = s.turn_deg >= thr
        sharp_out = (nxt is not None and nxt.gcode != 0 and nxt.start == s.end
                     and nxt.turn_deg >= thr)
        n_zone = sharp_in + sharp_out
        if n_zone == 0:
            out.append(s)
            continue
        if s.length < zone * (n_zone + 1):
            s.corner_zone = True
            out.append(s)
            continue
        cuts = ([zone] if sharp_in else []) + ([s.length - zone] if sharp_out else [])
        pts = [s.start] + [_lerp(s.start, s.end, d / s.length) for d in cuts] + [s.end]
        flags = ([True] if sharp_in else []) + [False] + ([True] if sharp_out else [])
        for j in range(len(pts) - 1):
            p = Segment(s.line_no, 1, pts[j], pts[j + 1], s.feed, s.spindle)
            p.length = math.dist(pts[j], pts[j + 1])
            p.tan_in = p.tan_out = s.tan_in
            p.turn_deg = s.turn_deg if j == 0 else 0.0
            p.corner_zone = flags[j]
            p.inserted = j < len(pts) - 2
            out.append(p)
    return out


def _lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def classify(segs):
    for s in segs:
        if s.gcode == 0:
            s.cls = "rapid"
        elif s.gcode == 1:
            s.cls = ("corner" if s.corner_zone else
                     "long_line" if s.length >= CLASSIFY["long_line"] else "short_line")
        else:
            s.cls = "small_arc" if s.radius < CLASSIFY["small_arc_r"] else "large_arc"


def load(lines):
    """解析 + 幾何 + 切分 + 分類，一次完成。"""
    segs = parse(lines)
    compute_geometry(segs)
    segs = split_corners(segs)
    classify(segs)
    return segs


# ---------------------------------------------------------------- 改寫
def apply_multipliers(segs, mult):
    for s in segs:
        if s.gcode == 0:
            s.new_feed = s.feed
        else:
            f = s.feed * mult.get(s.cls, 1.0)
            s.new_feed = round(min(max(f, MACHINE["f_min"]), MACHINE["f_max"]))


def write(lines, segs):
    """只改切削段的 F；註解、M 碼、Z 移動、G00 原樣保留。"""
    by_line = {}
    for s in segs:
        if s.gcode != 0:
            by_line.setdefault(s.line_no, []).append(s)
    out, modal_f = [], None
    for i, raw in enumerate(lines):
        line = raw.rstrip("\r\n")
        if i in by_line:
            for s in by_line[i]:
                body = (f"G01 X{s.end[0]:.4f} Y{s.end[1]:.4f}" if s.inserted
                        else F_WORD.sub("", line).rstrip())
                if s.new_feed != modal_f:
                    body = f"{body} F{s.new_feed:g}"
                    modal_f = s.new_feed
                out.append(body)
        else:
            if F_WORD.search(strip_comment(line)):
                modal_f = None
            out.append(line)
    return out


# ---------------------------------------------------------------- 驗證
def validate(orig_lines, new_lines, tol=1e-3):
    """回傳問題清單；空清單代表通過。"""
    issues = []
    a, b = load(orig_lines), load(new_lines)
    la = sum(s.length for s in a if s.gcode != 0)
    lb = sum(s.length for s in b if s.gcode != 0)
    if abs(la - lb) > tol:
        issues.append(f"切削路徑總長改變：{la:.4f} → {lb:.4f} mm")
    ra = [(s.start, s.end) for s in a if s.gcode == 0]
    rb = [(s.start, s.end) for s in b if s.gcode == 0]
    if ra != rb:
        issues.append("G00 快速移動被更動")
    ends_b = {(round(s.end[0], 3), round(s.end[1], 3)) for s in b}
    for s in a:
        if (round(s.end[0], 3), round(s.end[1], 3)) not in ends_b:
            issues.append(f"原始端點 {s.end} 不在新程式中")
            break
    for s in b:
        if s.gcode != 0 and not (MACHINE["f_min"] <= s.feed <= MACHINE["f_max"]):
            issues.append(f"第 {s.line_no + 1} 行 F{s.feed:g} 超出機台範圍")
    if _non_xy(orig_lines) != _non_xy(new_lines):
        issues.append("非 XY 移動單節（M 碼、Z、刀具等）內容有變動")
    return issues


def _non_xy(lines):
    """不含 X/Y 的單節（去掉 F 後）；這些行應該完全不變。"""
    out = []
    for l in lines:
        body = strip_comment(l)
        if re.search(r"[XY]\s*[-+]?\d", body):
            continue
        out.append(F_WORD.sub("", l).strip())
    return [l for l in out if l]
