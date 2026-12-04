"""
寫死在程式裡的簡體中文 UI 文字（HUD 警示、離線警示、開發者 UI、設定畫面）→ 繁體（台灣）。

這個 fork 的 events / alerts_offroad.json / 開發者 UI 文字是直接寫成簡體，不經過 tr()。
UI 語言為 zh-CHT 時，在顯示前轉換；其他語言原樣顯示（維持 fork 原本行為）。
在 UI 端轉換，所以切換語言後立即生效，selfdrived 不用重啟。

轉換方式：文字裡每一段連續中文先查詞組表（PHRASES，OpenCC s2twp + 台灣用語修正，
對應來源檔案裡的每一段中文字串），查不到的（例如格式化後拼接出的新片段）退回逐字轉換（CHARS）。
"""
import re
from functools import lru_cache

from openpilot.system.ui.lib.multilang import multilang
from openpilot.system.ui.lib.zh_convert_table import CHARS, PHRASES

TRADITIONAL = "zh-CHT"
_RUN = re.compile(r'[　-〿一-鿿＀-￯]+')


def _convert_run(match: re.Match) -> str:
  run = match.group(0)
  converted = PHRASES.get(run)
  if converted is not None:
    return converted
  return "".join(CHARS.get(c, c) for c in run)


@lru_cache(maxsize=4096)
def to_traditional(text: str) -> str:
  return _RUN.sub(_convert_run, text)


def zh_display(text: str) -> str:
  """顯示用：UI 語言為繁體中文時把寫死的簡體文字轉成繁體，其他語言原樣回傳。"""
  if not text or multilang.language != TRADITIONAL:
    return text
  return to_traditional(text)
