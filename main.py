"""CNC 2D 加工 AI agent 主程式。

用法：
  python main.py examples/demo_contour.nc "以縮短時間為主，但 Ra 不能超過 1.2"
  python main.py 你的程式.nc "表面精度為目標" --model models/surrogate.pkl
  python main.py 你的程式.nc            # 沒給指令時進入互動模式

模式關鍵字：時間／快／效率 → 時間優先；表面／粗糙 → 表面精度；
           尺寸／公差 → 尺寸精度；平衡／折衷 → 折衷平衡
可在指令中寫規格，例如「Ra 不超過 1.2」「公差 0.015」「時間最多多 10%」
"""

import argparse
import os
import subprocess
import sys

from cnc_agent import agent
from cnc_agent.surrogate import Surrogate

ROOT = os.path.dirname(os.path.abspath(__file__))


def ensure_model(path):
    if os.path.exists(path):
        return Surrogate.load(path)
    print(f"找不到 {path}，先用模擬資料訓練一個示範模型……")
    data = os.path.join(ROOT, "data", "synthetic_experiments.csv")
    if not os.path.exists(data):
        subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "make_synthetic_data.py"),
                        "--out", data], check=True)
    subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "train_surrogate.py"),
                    "--data", data, "--out", path], check=True)
    return Surrogate.load(path)


def main():
    p = argparse.ArgumentParser(description="CNC 2D 加工品質導向 G-code 優化 agent")
    p.add_argument("gcode", nargs="?", default=os.path.join(ROOT, "examples", "demo_contour.nc"))
    p.add_argument("command", nargs="?", default=None)
    p.add_argument("--model", default=os.path.join(ROOT, "models", "surrogate.pkl"))
    p.add_argument("--out", default=os.path.join(ROOT, "output"))
    p.add_argument("--pop", type=int, default=None)
    p.add_argument("--gen", type=int, default=None)
    a = p.parse_args()

    model = ensure_model(a.model)
    command = a.command or input("請輸入優化需求（例如：以縮短時間為主，但 Ra 不能超過 1.2）：\n> ")
    res = agent.run(a.gcode, command, model, a.out, pop=a.pop, gen=a.gen)

    print("\n" + agent.summary(res))
    print("\n輸出檔案：")
    for k, v in res.files.items():
        print(f"  {k:7s} {v}")


if __name__ == "__main__":
    main()
