"""基本測試：python -m pytest tests"""

import os
import sys

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)

import numpy as np  # noqa: E402

from cnc_agent import gcode, kinematics  # noqa: E402
from cnc_agent.agent import parse_command  # noqa: E402
from cnc_agent.surrogate import Surrogate  # noqa: E402

DEMO = os.path.join(ROOT, "examples", "demo_contour.nc")


def lines():
    with open(DEMO, encoding="utf-8") as fh:
        return fh.read().splitlines()


def test_parse_and_classify():
    segs = gcode.load(lines())
    classes = {s.cls for s in segs}
    assert {"long_line", "large_arc", "small_arc", "corner"} <= classes
    arcs = [s for s in segs if s.gcode in (2, 3)]
    assert abs(arcs[0].radius - 10) < 1e-6 and abs(arcs[1].radius - 5) < 1e-6


def test_rewrite_only_changes_feed():
    L = lines()
    segs = gcode.load(L)
    gcode.apply_multipliers(segs, {"long_line": 1.3, "corner": 0.7})
    new = gcode.write(L, segs)
    assert gcode.validate(L, new) == []


def test_validate_catches_geometry_change():
    L = lines()
    bad = [l.replace("X60.", "X61.") for l in L]
    assert gcode.validate(L, bad)


def test_time_increases_when_slower():
    segs = gcode.load(lines())
    cut = [s for s in segs if s.gcode != 0]
    t1, _ = kinematics.estimate_time(segs, [s.feed for s in cut])
    t2, _ = kinematics.estimate_time(segs, [s.feed * 0.5 for s in cut])
    assert t2 > t1


def test_parse_command():
    c = parse_command("以縮短時間為主，但 Ra 不能超過 1.2")
    assert c["mode"] == "time" and c["ra"] == 1.2
    assert parse_command("表面精度為目標")["mode"] == "surface"
    assert parse_command("尺寸精度為目標，公差 0.015")["tol"] == 0.015
    assert parse_command("折衷平衡")["mode"] == "balanced"


def test_surrogate_learns_trend():
    rng = np.random.default_rng(0)
    fz = rng.uniform(0.02, 0.15, 50)
    X = np.column_stack([fz, np.full(50, 190), np.ones(50), np.full(50, 2),
                         np.full(50, 10), np.zeros(50), np.zeros(50)])
    m = Surrogate(n_models=2).fit(X, 0.2 + 6 * fz, 0.003 + 0.05 * fz)
    p = m.predict(X[np.argsort(fz)[[0, -1]]])
    assert p["ra"][1] > p["ra"][0]
