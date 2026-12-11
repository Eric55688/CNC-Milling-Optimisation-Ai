"""第 2 層：物理引導的多任務預測模型（數位分身代理模型）。

結構
  Ra  = Ra_理論(fz, D) + 神經網路修正量
  尺寸誤差 = 神經網路直接預測
  - 一個 MLP 同時輸出兩個目標，共享隱藏層 → 多任務學習
  - 5 個 bootstrap 模型組成 ensemble → 預測平均值與不確定度（標準差）

輸入特徵（每一個路徑段一列）
  fz     每刃進給 mm/tooth = F / (S * z)
  vc     切削速度 m/min = pi * D * S / 1000
  ae, ap 切寬、切深 mm
  D      刀徑 mm
  kappa  路徑曲率 1/mm（直線為 0）
  corner 是否為轉角段 (0/1)

日後要加入主軸電流、振動訊號時，把 signals.py 擷取的特徵接在 FEATURES 後面即可。
"""

import math

import joblib
import numpy as np
from sklearn.neural_network import MLPRegressor
from sklearn.preprocessing import StandardScaler

FEATURES = ["fz", "vc", "ae", "ap", "D", "kappa", "corner"]
TARGETS = ["ra", "dim_err"]


def ra_physics(fz, D):
    """側壁進給痕理論值 (um)：峰谷高 h = fz^2 / (4D)，Ra 約 h/4。"""
    return 1000.0 * np.asarray(fz) ** 2 / (4.0 * np.asarray(D)) / 4.0


class Surrogate:
    def __init__(self, n_models=5, hidden=(32, 32), seed=0):
        self.n_models, self.hidden, self.seed = n_models, hidden, seed
        self.models, self.xs, self.ys = [], StandardScaler(), StandardScaler()
        self.x_min = self.x_max = None

    # ------------------------------------------------------------ 訓練
    def fit(self, X, y_ra, y_dim):
        X = np.asarray(X, float)
        resid = np.asarray(y_ra) - ra_physics(X[:, 0], X[:, 4])
        Y = np.column_stack([resid, y_dim])
        Xs, Ys = self.xs.fit_transform(X), self.ys.fit_transform(Y)
        self.x_min, self.x_max = X.min(0), X.max(0)
        rng = np.random.default_rng(self.seed)
        self.models = []
        for k in range(self.n_models):
            idx = rng.integers(0, len(X), len(X))
            m = MLPRegressor(hidden_layer_sizes=self.hidden, activation="tanh", alpha=1e-3,
                             max_iter=5000, random_state=self.seed + k)
            m.fit(Xs[idx], Ys[idx])
            self.models.append(m)
        return self

    # ------------------------------------------------------------ 預測
    def predict(self, X):
        """回傳 dict：ra, ra_std, dim, dim_std（皆為 array）。"""
        X = np.atleast_2d(np.asarray(X, float))
        Xs = self.xs.transform(X)
        P = np.stack([self.ys.inverse_transform(m.predict(Xs).reshape(len(X), -1))
                      for m in self.models])            # (models, n, 2)
        mean, std = P.mean(0), P.std(0)
        ra = np.maximum(mean[:, 0] + ra_physics(X[:, 0], X[:, 4]), 0.05)
        return {"ra": ra, "ra_std": std[:, 0],
                "dim": np.maximum(mean[:, 1], 0.0), "dim_std": std[:, 1]}

    def extrapolation(self, X):
        """每列超出訓練範圍的程度（以訓練範圍寬度正規化，0 = 範圍內）。"""
        X = np.atleast_2d(np.asarray(X, float))
        span = np.maximum(self.x_max - self.x_min, 1e-9)
        over = np.maximum(X - self.x_max, 0) + np.maximum(self.x_min - X, 0)
        return (over / span).max(1)

    def save(self, path):
        joblib.dump(self, path)

    @staticmethod
    def load(path):
        return joblib.load(path)


def segment_features(segs, feeds, tool, cut):
    """把切削段 + 一組 F 轉成特徵矩陣。"""
    D, z = tool["diameter"], tool["flutes"]
    rows = []
    for s, f in zip(segs, feeds):
        S = s.spindle or tool["spindle"]
        rows.append([f / (S * z), math.pi * D * S / 1000.0, cut["ae"], cut["ap"], D,
                     s.curvature, 1.0 if s.cls == "corner" else 0.0])
    return np.array(rows)
