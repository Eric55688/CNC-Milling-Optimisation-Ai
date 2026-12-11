"""全系統參數。請依實際機台、刀具、材料修改。"""

# 機台（查機台參數表，或用實測校正）
MACHINE = {
    "accel": 1500.0,        # 最大加速度 mm/s^2
    "junction_dev": 0.02,   # 轉角偏差容許量 mm（模擬前瞻降速）
    "rapid": 10000.0,       # G00 快速移動 mm/min
    "f_min": 50.0,          # F 下限 mm/min
    "f_max": 3000.0,        # F 上限 mm/min
}

# 刀具與切削條件（G-code 內有 S 時以 G-code 為準）
TOOL = {
    "diameter": 10.0,       # 刀徑 D (mm)
    "flutes": 3,            # 刃數 z
    "spindle": 6000.0,      # 預設主軸轉速 S (rpm)
}
CUT = {
    "ap": 2.0,              # 軸向切深 (mm)
    "ae": 1.0,              # 徑向切寬 (mm)
}

# 路徑段分類
CLASSIFY = {
    "long_line": 10.0,      # 直線長度 >= 此值為長直線 (mm)
    "small_arc_r": 6.0,     # 圓弧半徑 < 此值為小半徑圓弧 (mm)
    "corner_deg": 45.0,     # 轉角 >= 此值為尖角 (度)
    "corner_zone": 3.0,     # 尖角前後各切出多長當轉角段 (mm)
}

# NSGA-II
OPT = {
    "mult_low": 0.6,        # F 倍率下限
    "mult_high": 1.6,       # F 倍率上限
    "pop": 60,
    "gen": 80,
    "seed": 1,
    "unc_max": 0.25,        # 允許的最大 Ra 預測標準差 (um)
}

# 預設品質規格（指令中有寫時會被覆蓋）
SPEC = {
    "ra": 1.6,              # Ra 上限 (um)
    "tol": 0.02,            # 尺寸誤差上限 (mm)
    "time_budget": 1.2,     # 品質模式下允許的時間上限 = 原始時間 x 此值
}

CLASSES = ["long_line", "short_line", "large_arc", "small_arc", "corner"]
CLASS_ZH = {
    "long_line": "長直線", "short_line": "短直線", "large_arc": "大半徑圓弧",
    "small_arc": "小半徑圓弧", "corner": "轉角段", "rapid": "快速移動",
}
