# 架構細節

本文件逐層說明每個模組的演算法、輸入輸出、公式與邊界情況。總覽與規則見根目錄 `AGENTS.md`。

## 資料流

```
G-code 文字行
  │ gcode.parse()            每個含 X/Y 的單節 → Segment（模態 G、F、S、G90/G91）
  │ gcode.compute_geometry() 長度、圓弧半徑、起終點切線、與前段轉角 turn_deg
  │ gcode.split_corners()    尖角前後直線切出 corner_zone
  │ gcode.classify()         指定 cls
  ▼
segs ──► optimizer.Evaluator ──► NSGA-II ──► Pareto 解 ──► selector.select()
                │                                               │
     kinematics.estimate_time()                          chosen["mult"]
     surrogate.segment_features() + predict()                   │
                                                gcode.apply_multipliers → write → validate
                                                                │
                                                       report.* → output/
```

## 第 0 層：gcode.py

### parse(lines)
- 去除 `( )` 與 `;` 註解，轉大寫，用正規表示式 `([A-Z])\s*([-+]?\d*\.?\d+)` 取字。
- 模態：G0/1/2/3、F、S、G90/G91 會延續到後續單節。
- **只有含 X 或 Y 的單節產生 Segment**；只有 Z、M、T、S 的行被略過（但 F/S 會更新模態值）。
- 圓弧圓心：有 I/J 用 I/J（相對起點）；否則用 R，R>0 取小於 180° 的弧。

### compute_geometry(segs)
- 直線：長度、單位方向向量。
- 圓弧：半徑 = 起點到圓心距離；掃掠角依 G02（順時針）/G03（逆時針）計算，0 視為整圓。
  切線：CCW 為 (-sin a, cos a)，CW 取反。
- `turn_deg`：前一切削段終點切線與本段起點切線夾角。遇到 G00 會重置（G00 後第一段 turn_deg = 0）。

### split_corners(segs)
- 尖角定義：`turn_deg >= CLASSIFY["corner_deg"]`（預設 45°）。
- 直線若「進入」或「離開」尖角，前／後各切出 `corner_zone`（預設 3 mm）。
- 直線長度 < `corner_zone × (需切區段數 + 1)` 時不切，整段標記為轉角段。
- 切分產生的段落：除最後一段外 `inserted=True`，寫出時成為新的 `G01 X.. Y..` 單節；
  最後一段沿用原單節文字（只換 F）。
- 圓弧不切分。

### classify(segs)
`rapid`（G00）→ `corner`（corner_zone）→ 直線依長度分 `long_line`/`short_line`（門檻 10 mm）
→ 圓弧依半徑分 `small_arc`/`large_arc`（門檻 6 mm）。

### apply_multipliers / write
- `new_feed = clip(round(feed × mult[cls]), f_min, f_max)`，G00 不變。
- `write()`：依 `line_no` 把切分段寫回；F 只在與前一切削段不同時才寫（模態 F）。
  若非切削行（例如 `G01 Z-2. F200`）出現 F，會重置模態追蹤，確保下一切削段一定寫 F。

### validate(orig, new)
檢查：切削總長差 < 1e-3 mm、G00 起終點完全相同、所有原始端點存在、F 在範圍內、
不含 X/Y 的行（去掉 F 後）逐字相同。回傳問題字串清單。

## 時間模型：kinematics.py

1. 每段巡航速度上限 `vmax = F/60`；圓弧再限制 `sqrt(accel × R)`（向心加速度）。
2. 段間交界速度（junction deviation 模型，與 Grbl/Marlin 相同概念）：
   `v_j = sqrt(a · δ · sin(θ/2) / (1 − sin(θ/2)))`，θ 為轉角，δ = `junction_dev`。
   兩段之間有 G00 則交界速度為 0。
3. 前向、後向各掃一次，確保在每段長度內加減速可達。
4. 每段用梯形（或三角形）速度曲線積分時間。
5. G00 時間 = 總長 / rapid（未模擬加減速）。

**注意**：參數未經實機校正；控制器的實際前瞻演算法不同，結果只能當相對比較。

## 第 2 層：surrogate.py

- 特徵 `[fz, vc, ae, ap, D, kappa, corner]`，`fz = F / (S·z)`、`vc = π·D·S/1000`、`kappa = 1/R`（直線 0）。
- 物理基準：側壁進給痕峰谷高 `h = fz² / (4D)` mm，`Ra_phys ≈ h/4`，換算 µm：
  `Ra_phys = 1000 · fz² / (16 D)`。
- 模型學 `Ra − Ra_phys`（殘差）與 `dim_err`，兩個輸出共享隱藏層 (32, 32, tanh) → 多任務。
- X、Y 都做 StandardScaler；5 個 bootstrap MLP → 平均為預測、標準差為不確定度。
- 預測 Ra 下限截在 0.05 µm，尺寸誤差下限 0。
- `extrapolation(X)`：每列超出訓練範圍的程度（除以範圍寬度），0 代表在範圍內。
- 存檔用 joblib（含 scaler 與範圍）；sklearn 版本差太多時需重新訓練。

## 第 3 層：optimizer.py

- 決策變數：本程式中**出現過的**類別各一個倍率，範圍 `[mult_low, mult_high]`。
- 目標：`[time, ra_max, dim_max]`（全部最小化）。
- 限制（≤ 0 為可行）：`unc − unc_max`、`extrap`。
- pymoo NSGA2，預設 pop 60、gen 80、seed 1（結果可重現）。
- 無可行解時 `run_nsga2` 回傳空清單，`selector` 會退回原程式並說明。

## selector.py

- 可行解：`ra ≤ spec.ra` 且 `dim ≤ spec.tol`。
- time：可行解中時間最短。
- surface / dimension：時間 ≤ 原始 × `time_budget` 的可行解中，Ra／dim 最小；若沒有則放寬到所有可行解。
- balanced：三個目標各自 min-max 正規化後，離原點歐氏距離最小者（knee point）。
- 無可行解：選 `Σ max(超規比例, 0)` 最小者並提示。
- 評級：超規 → 不良；Ra ≤ 0.7·spec 且 dim ≤ 0.7·tol → 優；其餘合格。

## 第 4 層：agent.py

- `parse_command`：在指令中找各模式關鍵字，**最先出現**者為主模式；
  正規表示式擷取 `Ra … 數字`、`公差／尺寸誤差 … 數字`、`時間 … N%`。
- `run`：見 AGENTS.md 第 6 節；檔案命名 `{原檔名}_optimized.nc / _pareto.png / _path.png / _report.md`。
