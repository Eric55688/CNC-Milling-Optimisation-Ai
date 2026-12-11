# AGENTS.md — 給所有 AI 助手的專案說明

> 這份文件是本 repo 給 AI（Claude、Codex、Gemini、Copilot、Cursor 等）的唯一主說明。
> `CLAUDE.md`、`GEMINI.md`、`.github/copilot-instructions.md` 都只是指向這裡。
> 修改程式後若改變了本文件描述的任何行為，**必須同步更新本文件與 `docs/`**。

## 1. 專案在做什麼

一個 CNC 銑削的 AI agent：輸入一支 **2D G-code**（XY 平面輪廓／口袋）和一句自然語言需求，
系統會：

1. 預測這次加工的表面粗糙度 Ra、尺寸誤差，評定 優／合格／不良
2. 用 NSGA-II 在「加工時間、Ra、尺寸誤差」之間找 Pareto 最佳取捨
3. 依模式（時間優先／表面精度／尺寸精度／折衷平衡）選一個解
4. 輸出**只改 F 值**的新 G-code、Pareto 圖、路徑倍率圖、Markdown 報告

研究背景：碩士期中專題。文獻定位為回顧論文 applsci-16-11276 分類中的
I2（加工結果預測）＋ I3/I4（跨件離線優化）。

## 2. 範圍（不要擅自擴大）

| 在範圍內 | 不在範圍內（除非使用者明確要求） |
|---|---|
| 2D：G00/G01/G02/G03，G17 XY 平面，G90/G91 | Z 向輪廓、3D 曲面、多軸、G18/G19 |
| 離線優化（加工前改程式） | 加工中即時控制、CNC override、控制器通訊 |
| 只調整進給率 F | 改路徑幾何、改刀具、改 S、改切深切寬 |
| 單一刀具程式 | 換刀排序、空跑路徑優化 (TSP) |

## 3. 指令

```bash
pip install -r requirements.txt
python main.py examples/demo_contour.nc "以縮短時間為主，但 Ra 不能超過 1.2"
python main.py examples/demo_contour.nc "表面精度為目標"
python scripts/make_synthetic_data.py            # 產生模擬 DOE 資料
python scripts/train_surrogate.py --data data/synthetic_experiments.csv
python -m pytest tests                           # 修改後一定要跑，6 個測試須全過
```

`models/surrogate.pkl` 不進 git；`main.py` 找不到時會自動用模擬資料訓練。
完整執行約 7 秒（NSGA-II pop 60 × gen 80）。除錯時可加 `--pop 20 --gen 10` 加速。

## 4. 檔案地圖

```
main.py                    CLI 入口；確保模型存在 → agent.run() → 印出摘要
cnc_agent/
  config.py                所有可調參數（機台、刀具、分類門檻、NSGA-II、預設規格）
  gcode.py         第0層   解析、幾何、轉角切分、分類、改寫 F、安全驗證
  kinematics.py            加工時間估算（梯形速度曲線 + 轉角限速）
  signals.py       第1層   （選配，尚未接入流程）訊號 FFT 特徵；期末換 1D-CNN
  surrogate.py     第2層   物理引導多任務 MLP ensemble：Ra、尺寸誤差、不確定度
  optimizer.py     第3層   Evaluator（倍率 → 整支程式指標）、NSGA-II
  selector.py              四種模式選解、優劣評級
  agent.py         第4層   指令解析 parse_command()、主流程 run()、summary()
  report.py                Pareto 圖、路徑倍率圖、Markdown 報告
scripts/                   資料產生、模型訓練（含 5-fold 交叉驗證）
data/                      experiments_template.csv（真實資料格式）、synthetic_experiments.csv
examples/demo_contour.nc   範例程式（含尖角、R10、R5 圓弧）
tests/test_pipeline.py     端到端與單元測試
docs/                      ARCHITECTURE.md、DEBUGGING.md、DECISIONS.md
```

## 5. 不可破壞的規則（Invariants）

改程式時，以下任何一條被破壞都算 bug：

1. **路徑幾何不變**：輸出程式的切削總長、所有原始端點、G00 移動必須和原程式相同。
   唯一允許新增的單節是 `split_corners()` 插入的 `G01 X.. Y..`，且該點必須落在原直線上。
2. **只改切削段的 F**：不含 X/Y 的單節（M 碼、T、S、Z 下刀、註解）必須逐字保留（F 除外）。
3. **F 必須在 `MACHINE["f_min"]..["f_max"]` 內**。
4. **`gcode.validate()` 有任何問題就不輸出 G-code 檔**（`agent.run()` 已實作，不可移除）。
5. **NSGA-II 不可讓模型外插**：限制 `extrap <= 0`（fz 等特徵不超出訓練範圍）與 `unc <= OPT["unc_max"]`。
6. **找不到符合規格的解時要明講**，不可假裝合格（見 `selector.select()`）。
7. 單位固定：長度 mm、F mm/min、S rpm、fz mm/tooth、vc m/min、**Ra µm**、**dim_err mm**、時間 s。

## 6. 核心資料結構與介面

`gcode.Segment`（dataclass）：一個移動單節或其切分後的一段。
重要欄位：`line_no`（原始行號，0 起算）、`gcode`（0/1/2/3）、`start`/`end`（mm）、
`feed`、`spindle`、`radius`、`length`、`turn_deg`（與前一切削段的轉角）、
`cls`（`long_line|short_line|large_arc|small_arc|corner|rapid`）、
`corner_zone`、`inserted`（切分產生的新單節）、`new_feed`。

主流程（`agent.run`）：

```
lines ─gcode.load()→ segs ─Evaluator(segs, model)
      baseline = ev.evaluate({每類: 1.0})
      pareto   = run_nsga2(ev)                  # list[dict]
      chosen   = selector.select(pareto, mode, spec, baseline)
      gcode.apply_multipliers(segs, chosen["mult"]) → gcode.write() → gcode.validate()
      report.*  → output/
```

`Evaluator.evaluate(mult)` 回傳 dict：
`mult, time, ra, dim, unc, extrap, seg_ra, seg_dim`
（`ra`、`dim` 是所有切削段的**最大值**，代表最差位置）。

`parse_command(text)` 回傳 `{"mode", "ra", "tol", "time_budget"}`。
要換成 LLM 解析時，只要輸出同格式 dict，其他程式不用改。

`Surrogate.predict(X)` 回傳 `{"ra", "ra_std", "dim", "dim_std"}`；
X 欄位順序固定為 `surrogate.FEATURES = [fz, vc, ae, ap, D, kappa, corner]`。

## 7. 現況與已知限制（請不要把它當成已驗證的成果）

- **目前模型是用模擬資料訓練的**（`scripts/make_synthetic_data.py` 內的假設公式），
  所有 Ra／時間改善數字只代表流程可運作，不是實驗結果。報告或回答使用者時必須說明這點。
- 加工時間模型參數（`accel`、`junction_dev`）尚未用實機校正。
- 只預測側壁 Ra；底面 Ra 主要受 ae 影響，本系統不處理。
- 切削條件 ae、ap、D 在整支程式中視為固定（取自 `config.CUT`、`config.TOOL`）。
- 刀具半徑補償 G41/G42 不展開；座標視為刀心路徑。
- `signals.py` 尚未接進預測流程。

## 8. 修改指南

| 想做的事 | 改哪裡 |
|---|---|
| 換機台／刀具／材料參數 | `config.py` |
| 新增路徑段類別 | `gcode.classify()`、`config.CLASSES`、`config.CLASS_ZH`、`optimizer.Evaluator.classes` 排序 |
| 新增預測特徵（例如訊號特徵） | `surrogate.FEATURES`、`surrogate.segment_features()`、資料 CSV 欄位、重新訓練 |
| 新增優化目標 | `optimizer._Problem`（`n_obj`、`out["F"]`）、`selector`、`report.plot_pareto` |
| 新增模式 | `selector.MODES`、`selector.select()`、`agent.KEYWORDS` |
| 換指令解析為 LLM | 只替換 `agent.parse_command()` |
| 換成真實資料 | 照 `data/experiments_template.csv` 整理，`scripts/train_surrogate.py --data` |

## 9. 協作規範（多 AI 共同維護）

- 先讀本文件與 `docs/DEBUGGING.md`，再動程式。
- 每次修改：跑 `python -m pytest tests`；新功能要加測試。
- 修 bug 先寫一個能重現的測試，再修。
- 重大設計變更寫進 `docs/DECISIONS.md`（日期、決定、理由、替代方案）。
- 註解與文件用繁體中文；變數與函式名稱用英文。
- 不要提交 `models/*.pkl`、`output/`、`.venv/`。
- commit 訊息格式：`類型: 說明`，類型用 `feat` / `fix` / `docs` / `test` / `refactor`。
