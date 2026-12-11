"""訓練第 2 層預測模型，並用留一交叉驗證 (LOOCV) 報告準確度。

用法：
  python scripts/train_surrogate.py --data data/synthetic_experiments.csv
  python scripts/train_surrogate.py --data data/my_experiments.csv --out models/surrogate.pkl
"""

import argparse
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from cnc_agent.surrogate import FEATURES, Surrogate  # noqa: E402


def cross_validate(X, ra, dim, k=5, seed=0):
    rng = np.random.default_rng(seed)
    idx = rng.permutation(len(X))
    folds = np.array_split(idx, k)
    pr, pd_ = np.zeros(len(X)), np.zeros(len(X))
    for f in folds:
        tr = np.setdiff1d(idx, f)
        m = Surrogate(n_models=3).fit(X[tr], ra[tr], dim[tr])
        p = m.predict(X[f])
        pr[f], pd_[f] = p["ra"], p["dim"]
    return pr, pd_


def r2(y, p):
    return 1 - ((y - p) ** 2).sum() / ((y - y.mean()) ** 2).sum()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/synthetic_experiments.csv")
    ap.add_argument("--out", default="models/surrogate.pkl")
    a = ap.parse_args()

    df = pd.read_csv(a.data)
    missing = [c for c in FEATURES + ["ra", "dim_err"] if c not in df.columns]
    if missing:
        sys.exit(f"資料缺少欄位：{missing}（請參考 data/experiments_template.csv）")
    X = df[FEATURES].to_numpy(float)
    ra, dim = df["ra"].to_numpy(float), df["dim_err"].to_numpy(float)

    pr, pdim = cross_validate(X, ra, dim)
    mape = np.mean(np.abs(pr - ra) / ra) * 100
    print(f"資料筆數 {len(df)}")
    print(f"5-fold 交叉驗證  Ra：R² = {r2(ra, pr):.3f}，MAPE = {mape:.1f}%")
    print(f"                尺寸誤差：R² = {r2(dim, pdim):.3f}，"
          f"MAE = {np.mean(np.abs(pdim - dim)) * 1000:.2f} um")

    model = Surrogate().fit(X, ra, dim)
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    model.save(a.out)
    print(f"模型已儲存 → {a.out}")


if __name__ == "__main__":
    main()
