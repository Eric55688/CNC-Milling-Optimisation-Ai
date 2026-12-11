# 除錯指南（症狀 → 原因 → 檢查位置）

先用快速設定重現問題：

```bash
python main.py 問題程式.nc "折衷平衡" --pop 20 --gen 10
python -m pytest tests -x -q
```

快速檢查解析結果：

```python
from cnc_agent import gcode
L = open("問題程式.nc", encoding="utf-8").read().splitlines()
for s in gcode.load(L):
    print(s.line_no + 1, s.gcode, s.cls, s.start, s.end, round(s.length, 3), round(s.turn_deg, 1))
```

| 症狀 | 可能原因 | 查哪裡 |
|---|---|---|
| 某些移動沒被解析 | 該行沒有 X/Y（例如只有 I/J 的整圓）、使用 G18/G19、有不認得的語法 | `gcode.parse()` |
| 圓弧半徑或長度怪異 | R 格式正負號、I/J 為絕對座標的控制器（少數機型）、整圓 | `_arc_center()`、`compute_geometry()` |
| 「切削路徑總長改變」驗證失敗 | `split_corners` 插入點不在原直線上、`write()` 少寫或重複寫單節 | `split_corners()`、`write()` |
| 「非 XY 移動單節內容有變動」 | `write()` 改到不該改的行、行尾 `\r` 處理 | `write()`、`_non_xy()` |
| 「原始端點不在新程式中」 | 座標四捨五入（目前取 4 位小數；比較時取 3 位） | `write()` 的格式字串 |
| 輸出 F 和預期不同 | 倍率被 `f_min/f_max` 截斷、模態 F 未重寫 | `apply_multipliers()`、`write()` |
| 加工時間幾乎不隨 F 變 | 小線段多或轉角多，速度受加速度限制（屬正常）；或 `accel` 設太小 | `kinematics.py`、`config.MACHINE` |
| NSGA-II 回傳空清單 | 原始 fz 已超出訓練資料範圍（`extrap > 0`）或不確定度太高 | `surrogate.extrapolation()`、`config.OPT["unc_max"]`、補資料 |
| 所有解都不合格 | 規格太嚴、或切深切寬太大 | 看 `baseline` 與 Pareto 圖；調 `config.CUT` |
| 預測 Ra 全部一樣 | 模型沒學到（資料太少、特徵沒變化）、特徵順序錯 | `surrogate.FEATURES`、`train_surrogate.py` 的交叉驗證 R² |
| 載入模型失敗 | sklearn 版本不同 | 刪除 `models/surrogate.pkl` 重新訓練 |
| 中文圖表變方塊 | 系統沒有中文字型 | `report.py` 開頭的字型清單 |
| 模式判斷錯 | 關鍵字衝突（例如「精度」同時屬於表面與尺寸） | `agent.KEYWORDS`（取最先出現者） |

## 回報問題時請附上

1. 使用的 G-code（或最小可重現片段）
2. 指令文字
3. `python main.py ...` 完整輸出
4. `config.py` 是否改過
