"""第 4 層：Agent。解析指令 → 評估原程式 → NSGA-II → 選解 → 改寫 → 驗證 → 報告。

指令解析目前用規則式（關鍵字 + 數字擷取），不需要網路與 API。
之後若要換成 LLM，只要讓 LLM 輸出和 parse_command() 相同格式的 dict 即可，
其餘流程完全不用改。
"""

import os
import re
from dataclasses import dataclass, field

from . import gcode, report
from .config import CUT, SPEC, TOOL
from .optimizer import Evaluator, run_nsga2
from .selector import MODES, grade, select

KEYWORDS = [
    ("balanced", ["平衡", "折衷", "兼顧", "balance"]),
    ("dimension", ["尺寸", "公差", "dimension"]),
    ("surface", ["表面", "粗糙", "光滑", "surface", "精度"]),
    ("time", ["時間", "快", "效率", "產能", "time"]),
]


def parse_command(text):
    """把自然語言指令轉成 {mode, ra, tol, time_budget}。"""
    spec = dict(SPEC)
    t = text.lower()
    mode = "balanced"
    first = len(t) + 1
    for m, words in KEYWORDS:           # 取最先出現的意圖當主要模式
        for w in words:
            i = t.find(w.lower())
            if 0 <= i < first:
                first, mode = i, m
    if mode == "surface" and "尺寸精度" in text and text.find("尺寸精度") <= first:
        mode = "dimension"

    m = re.search(r"ra[^0-9]{0,12}([0-9]*\.?[0-9]+)", t)
    if m:
        spec["ra"] = float(m.group(1))
    m = re.search(r"(?:公差|尺寸誤差|tol)[^0-9]{0,12}([0-9]*\.?[0-9]+)", t)
    if m:
        spec["tol"] = float(m.group(1))
    m = re.search(r"時間[^0-9]{0,12}([0-9]+)\s*%", t)
    if m:
        spec["time_budget"] = 1 + float(m.group(1)) / 100
    return {"mode": mode, **spec}


@dataclass
class Result:
    command: dict
    baseline: dict
    chosen: dict
    pareto: list
    reason: str
    issues: list
    files: dict = field(default_factory=dict)


def run(gcode_path, command_text, model, out_dir="output", tool=TOOL, cut=CUT,
        pop=None, gen=None):
    os.makedirs(out_dir, exist_ok=True)
    with open(gcode_path, encoding="utf-8", errors="ignore") as fh:
        lines = fh.read().splitlines()

    cmd = parse_command(command_text)
    segs = gcode.load(lines)
    ev = Evaluator(segs, model, tool, cut)

    baseline = ev.evaluate({c: 1.0 for c in ev.classes})
    baseline["grade"] = grade(baseline["ra"], baseline["dim"], cmd)

    pareto = run_nsga2(ev, pop=pop, gen=gen)
    chosen, reason = select(pareto, cmd["mode"], cmd, baseline)
    chosen["grade"] = grade(chosen["ra"], chosen["dim"], cmd)

    gcode.apply_multipliers(segs, chosen["mult"])
    new_lines = gcode.write(lines, segs)
    issues = gcode.validate(lines, new_lines)

    base = os.path.splitext(os.path.basename(gcode_path))[0]
    files = {"gcode": os.path.join(out_dir, f"{base}_optimized.nc")}
    if not issues:
        with open(files["gcode"], "w", encoding="utf-8") as fh:
            fh.write("\n".join(new_lines) + "\n")
    else:
        files.pop("gcode")

    res = Result(cmd, baseline, chosen, pareto, reason, issues, files)
    files["pareto"] = report.plot_pareto(res, os.path.join(out_dir, f"{base}_pareto.png"))
    files["path"] = report.plot_path(segs, chosen["mult"], os.path.join(out_dir, f"{base}_path.png"))
    files["report"] = report.write_markdown(res, segs, os.path.join(out_dir, f"{base}_report.md"))
    return res


def summary(res):
    b, c, cmd = res.baseline, res.chosen, res.command
    dt = (c["time"] - b["time"]) / b["time"] * 100
    lines = [
        f"模式：{MODES[cmd['mode']]}　規格：Ra ≤ {cmd['ra']} um，尺寸誤差 ≤ {cmd['tol']} mm",
        f"原程式：時間 {b['time']:.1f} s，預測 Ra {b['ra']:.2f} um，尺寸誤差 {b['dim'] * 1000:.1f} um → {b['grade']}",
        f"優化後：時間 {c['time']:.1f} s ({dt:+.1f}%)，預測 Ra {c['ra']:.2f} um，"
        f"尺寸誤差 {c['dim'] * 1000:.1f} um → {c['grade']}",
        "倍率：" + "、".join(f"{report.zh(k)} ×{v:.2f}" for k, v in c["mult"].items()),
        f"選解依據：{res.reason}",
        "安全驗證：" + ("通過" if not res.issues else "未通過 → " + "；".join(res.issues)),
    ]
    return "\n".join(lines)
