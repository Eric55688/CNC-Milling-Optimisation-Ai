"""CNC 2D 加工品質導向 G-code 優化 AI agent。

層級
  gcode.py      第 0 層：解析、分類、改寫、驗證
  signals.py    第 1 層：訊號特徵（選配，期末接 1D-CNN）
  surrogate.py  第 2 層：物理引導多任務預測模型（Ra、尺寸誤差、不確定度）
  optimizer.py  第 3 層：NSGA-II 多目標最佳化
  selector.py   依模式選解、評定優劣
  agent.py      第 4 層：指令解析與整體流程
  report.py     圖表與報告
"""

__version__ = "0.1.0"
