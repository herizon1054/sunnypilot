# 繁體中文（zh-CHT）產生工具

需要 OpenCC：`pip install opencc`（只在 PC 上執行，裝置不需要）。

```bash
# 1. 由 zh-CHS 補齊 zh-CHT 翻譯檔（已有的 zh-CHT 人工翻譯保留，只填缺的／空的）
python3 tools/zh_convert/fill_cht.py openpilot/selfdrive/ui/translations

# 2. 重新產生寫死簡體字（events、alerts_offroad.json、開發者 UI、設定畫面）的轉換表
python3 tools/zh_convert/gen_zh_table.py . openpilot/system/ui/lib/zh_convert_table.py
```

台灣用語修正放在 `zh_tw.py` 的 `FIXES`。
