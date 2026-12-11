# CNC 2D 加工品質導向 G-code 優化 AI agent

輸入一支 2D 輪廓或口袋加工的 G-code，加上一句優化需求（例如「以縮短時間為主，但 Ra 不能超過 1.2」）。
系統會評估這次加工的優劣，找出時間、Ra、尺寸誤差的最佳取捨，輸出只改 F 值的新 G-code、Pareto 圖、路徑倍率圖和報告。

> 給 AI 協作者：請先讀 [AGENTS.md](AGENTS.md)，細節在 [docs/](docs/)。

## 架構

```
G-code ─▶ 第0層 gcode.py      解析、路徑段分類（長直線／短直線／大圓弧／小圓弧／轉角段）
          第1層 signals.py    （選配）主軸電流、振動訊號特徵；期末接 1D-CNN
          第2層 surrogate.py  物理引導多任務模型：Ra = 理論值 + MLP 修正；同時預測尺寸誤差
                              5 個模型 ensemble → 預測不確定度
          第3層 optimizer.py  NSGA-II：決策變數 = 每類路徑段的 F 倍率
                              目標 = 時間、最差 Ra、最大尺寸誤差
                              限制 = 不確定度上限、不可超出訓練資料範圍
                selector.py   依模式從 Pareto 解中選一個；評定 優／合格／不良
          第4層 agent.py      解析指令 → 整個流程 → 安全驗證 → 報告
                kinematics.py 梯形速度曲線估算實際加工時間（含轉角降速）
```

## 用 VS Code 開始

1. 用 VS Code「開啟資料夾」選這個專案。
2. 開終端機安裝套件：
   ```
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```
3. 按 F5，選「執行 agent（範例：時間優先）」。第一次執行會自動用模擬資料訓練一個示範模型。
4. 結果在 `output/` 資料夾。

或用終端機：

```
python main.py examples/demo_contour.nc "以縮短時間為主，但 Ra 不能超過 1.2"
python main.py examples/demo_contour.nc "表面精度為目標"
python main.py examples/demo_contour.nc "尺寸精度為目標，公差 0.015"
python main.py examples/demo_contour.nc "折衷平衡"
python -m pytest tests
```

## 指令格式

| 模式 | 關鍵字 | 選解規則 |
|---|---|---|
| 時間優先 | 時間、快、效率 | 符合 Ra 與尺寸規格的解中，時間最短 |
| 表面精度 | 表面、粗糙 | 時間 ≤ 原始 × 1.2 的解中，Ra 最小 |
| 尺寸精度 | 尺寸、公差 | 時間 ≤ 原始 × 1.2 的解中，尺寸誤差最小 |
| 折衷平衡 | 平衡、折衷（預設） | Pareto 前緣的 knee point |

可以在指令裡寫規格：`Ra 不超過 1.2`、`公差 0.015`、`時間最多多 10%`。

## 換成真實資料（重要）

目前的模型是用 `scripts/make_synthetic_data.py` 產生的**模擬資料**訓練的，數值只用來展示流程。

1. 依 `data/experiments_template.csv` 的欄位整理 DOE 實驗結果，每一列是「某組參數下、某一種路徑段」的量測值：
   - `fz` 每刃進給 (mm/tooth)、`spindle`、`flutes`、`feed`
   - `vc` 切削速度 (m/min) = π·D·S/1000
   - `ae`、`ap`、`D`（mm）
   - `kappa` 曲率 = 1/圓弧半徑（直線填 0）
   - `corner` 是否量在轉角後 3 mm 內 (0/1)
   - `ra` 側壁 Ra (µm)、`dim_err` 尺寸誤差 (mm)
2. 訓練：`python scripts/train_surrogate.py --data data/my_experiments.csv`
3. 修改 `cnc_agent/config.py` 裡的機台加速度、F 上下限、刀具、切深切寬。

## 安全設計

- 只改切削段的 F；路徑座標、G00、Z 移動、M 碼原樣保留（轉角處會插入位於原路徑上的分割點）。
- 輸出前自動驗證：路徑總長不變、端點不變、F 在機台範圍內。驗證未通過就不輸出 G-code。
- NSGA-II 限制 fz 不能超出訓練資料範圍，避免模型外插。
- 所有數值都是模型預測，上機前請先用模擬軟體（如 CAMotics）檢查並空跑。

## 下一步

- [ ] 收集真實 DOE 資料，取代模擬資料
- [ ] 用碼表或機台時間校正 `MACHINE["accel"]`、`junction_dev`
- [ ] 錄主軸電流，用 `signals.py` 或 1D-CNN 加入預測特徵
- [ ] 比較基準：原程式、DOE 最佳固定 F、刀具廠建議參數
- [ ] 指令解析改用 LLM（只要輸出和 `parse_command()` 相同的 dict）
