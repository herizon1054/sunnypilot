# 繁體／簡體中文介面說明（XL-devtest261204）

本分支的 UI 同時支援繁體中文（zh-CHT）與簡體中文（zh-CHS），**預設改為繁體**。範圍涵蓋設定頁、tizi（comma 3X）與 mici（comma 4）的 HUD 警示、離線警示、開發者 UI 和設定畫面。

## 1. 預設語言

- `params_keys.h`：`LanguageSetting` 預設值由 `zh-CHS` 改為 `zh-CHT`。
- manager 開機時會替未設定的 param 寫入預設值，所以**新安裝的裝置**會是繁體。
- 已經存過語言的裝置會保留原本的設定。要改成繁體，請在 設定 > 裝置 > 語言 選擇「中文（繁體）」，或刪除 `/data/params/d/LanguageSetting` 後重開機。
- `application.py`：原本只有 zh-CHS 會把字型放大 1.1 倍，現在 zh-CHT 也一樣（**刻意的修改**，讓兩種中文版面一致）。

## 2. 設定頁（經 `tr()` 的文字）

- `app_zh-CHT.po` 原本只有 291 條，與 sunnypilot 上游相同。zh-CHS 有 740 條，多出來的是這個 fork 的設定頁文字。
- 現在已由 zh-CHS 補齊為 734 條，其中 732 條有譯文，與 zh-CHS 相同。原有的 zh-CHT 人工翻譯（215 條）**全部保留**，只補缺少或空白的條目。
- 轉換方式：OpenCC `s2twp`（台灣用語：軟體、設定、網路、記憶體…），再加上詞彙修正（鏡頭、傳輸線、點擊、車道置中、參數）。
- 佔位符（`{}`、`%n`、`<br>`）與 zh-CHS 一致。有 4 條的 `<br>` 數量本來就跟 msgid 不同，zh-CHS 原檔即是如此。

## 3. 寫死在程式裡的簡體字（HUD 等）

這個 fork 的警示文字直接寫成簡體，沒有經過 `tr()`，包括：

- `selfdrive/selfdrived/events.py`
- sunnypilot `events.py`、`events_base.py`
- `alerts_offroad.json`
- 開發者 UI `elements.py`
- 設定畫面 `widgets/setup.py`

做法是在 **UI 端顯示前轉換**：`openpilot/system/ui/lib/zh_convert.py` 的 `zh_display()`。

- UI 語言為 zh-CHT 時轉成繁體，其他語言原樣顯示（維持 fork 原本行為）。
- 因為是在 UI 端轉換，切換語言後**立即生效**，selfdrived 不必重啟。
- 每一段連續中文先查詞組表 `PHRASES`（由上述來源中的每段中文以 s2twp 產生）。查不到的（例如格式化後拼出的新片段）改用逐字表 `CHARS`。一簡對多繁的字（干、发、后、台…）不放入逐字表，只靠詞組表處理。
- 結果有 LRU 快取，HUD 每幀呼叫不會重複轉換。

掛載點：

| 介面 | 檔案 |
| --- | --- |
| HUD 警示：tizi、sunnypilot tizi、mici 共用 | `selfdrive/ui/onroad/alert_renderer.py` 的 `get_alert()` |
| 開發者 UI（右側欄、底部列） | `selfdrive/ui/sunnypilot/onroad/developer_ui/elements.py` 的 `UiElement.__post_init__` |
| 離線警示（tizi） | `selfdrive/ui/widgets/offroad_alerts.py` |
| 離線警示（mici） | `selfdrive/ui/mici/layouts/offroad_alerts.py` |
| 設定畫面「點擊進入／行駛模式／設定模式」 | `selfdrive/ui/widgets/setup.py` |

驗證：所有來源字串在 zh-CHT 下轉換後，已沒有任何簡體字殘留；在 zh-CHS 下則原樣不變。

## 4. 之後修改文字時

需要 PC 上的 OpenCC（`pip install opencc`），見 `tools/zh_convert/README.md`：

```bash
python3 tools/zh_convert/fill_cht.py openpilot/selfdrive/ui/translations          # 新增設定頁文字後補 zh-CHT
python3 tools/zh_convert/gen_zh_table.py . openpilot/system/ui/lib/zh_convert_table.py  # 改了 events／警示文字後
```

沒有重新產生也不會出錯：新的片段會改用逐字轉換，只是遇到一簡對多繁的字時可能保留簡體。

## 5. 未處理的部分

- `navd` 把 `LanguageSetting` 直接交給 Mapbox，而 `zh-CHT`、`zh-CHS` 都不是 Mapbox 的語言代碼。這是原本就有的行為，沒有修改。
- sunnylink 網頁端的設定文字（`settings_ui_src/*.yaml`）是英文，由 sunnylink 前端顯示，不在這次範圍內。
