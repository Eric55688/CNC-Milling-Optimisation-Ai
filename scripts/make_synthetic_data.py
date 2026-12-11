"""產生「模擬」DOE 實驗資料，只用來讓整套流程先跑起來。

真實實驗數據收齊後，請照 data/experiments_template.csv 的欄位整理，
再執行 train_surrogate.py --data 你的檔案.csv，這支程式就用不到了。

模擬的關係（假設值，非實測）：
  - Ra 隨每刃進給 fz 上升，圓弧曲率會放大有效進給，轉角處額外變差
  - 尺寸誤差（刀具偏擺）隨切削負荷 fz*ap*ae 上升，轉角處加大
"""

import argparse
import math
import os

import numpy as np
import pandas as pd


def true_process(fz, vc, ae, ap, D, kappa, corner, rng):
    fz_eff = fz * (1 + 0.5 * D * kappa)
    ra = (0.15 + 62.5 * fz_eff ** 2 / D + 5.5 * fz_eff + 25.0 / vc
          + corner * 0.25 * fz / 0.05)
    dim = (0.003 + 0.12 * fz * (ap / D) * (1 + 0.5 * ae)
           + corner * 0.008 * fz / 0.05 + 0.02 * kappa * fz)
    ra *= 1 + rng.normal(0, 0.05, np.shape(fz))
    dim *= 1 + rng.normal(0, 0.08, np.shape(fz))
    return ra, dim


def main():
    ap_ = argparse.ArgumentParser()
    ap_.add_argument("--n", type=int, default=60)
    ap_.add_argument("--out", default="data/synthetic_experiments.csv")
    ap_.add_argument("--seed", type=int, default=7)
    a = ap_.parse_args()
    rng = np.random.default_rng(a.seed)

    n = a.n
    D = rng.choice([6.0, 8.0, 10.0], n)
    S = rng.uniform(4000, 9000, n)
    z = 3
    fz = rng.uniform(0.02, 0.15, n)
    df = pd.DataFrame({
        "run_id": np.arange(1, n + 1),
        "fz": fz,
        "spindle": S,
        "flutes": z,
        "feed": fz * S * z,
        "vc": math.pi * D * S / 1000,
        "ae": rng.uniform(0.5, 3.0, n),
        "ap": rng.uniform(1.0, 4.0, n),
        "D": D,
        "kappa": rng.choice([0, 0, 1 / 20, 1 / 10, 1 / 5, 1 / 3], n),
        "corner": rng.choice([0, 0, 1], n),
    })
    df["ra"], df["dim_err"] = true_process(df.fz, df.vc, df.ae, df.ap, df.D, df.kappa,
                                           df.corner, rng)
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    df.round(5).to_csv(a.out, index=False)
    print(f"已產生 {n} 筆模擬資料 → {a.out}")


if __name__ == "__main__":
    main()
