"""第 1 層（選配）：加工訊號特徵擷取。

期中版本只用加工參數預測 Ra，這個模組先提供 FFT 頻帶能量特徵，
讓你在實驗時就把主軸電流或振動訊號錄下來、整理成特徵。

期末升級為 1D-CNN 時的做法：
  1. 每個路徑段切出一段訊號視窗（例如 0.2 s）
  2. 用 1D-CNN（或 STFT 頻譜圖 + 2D-CNN）把視窗轉成特徵向量
  3. 把特徵向量接在 surrogate.FEATURES 後面，一起訓練多任務模型
"""

import numpy as np


def band_energy(signal, fs, bands=((0, 200), (200, 1000), (1000, 3000), (3000, 8000))):
    """回傳各頻帶的能量（RMS^2），以及整段 RMS。"""
    x = np.asarray(signal, float)
    x = x - x.mean()
    spec = np.abs(np.fft.rfft(x)) ** 2 / len(x)
    freq = np.fft.rfftfreq(len(x), 1 / fs)
    feats = [spec[(freq >= lo) & (freq < hi)].sum() for lo, hi in bands]
    return np.array(feats + [np.sqrt((x ** 2).mean())])


def tooth_pass_ratio(signal, fs, spindle_rpm, flutes):
    """刀齒通過頻率附近的能量占比；比例下降、其他峰值升高常代表顫振。"""
    x = np.asarray(signal, float) - np.mean(signal)
    spec = np.abs(np.fft.rfft(x)) ** 2
    freq = np.fft.rfftfreq(len(x), 1 / fs)
    ftp = spindle_rpm / 60.0 * flutes
    near = np.zeros_like(freq, bool)
    for k in range(1, 6):
        near |= np.abs(freq - k * ftp) < 0.05 * ftp
    return spec[near].sum() / max(spec.sum(), 1e-12)
