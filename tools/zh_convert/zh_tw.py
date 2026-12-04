"""簡體 → 繁體（台灣用語）：OpenCC s2twp，再套本 fork 的詞彙修正。"""
import opencc

_cc = opencc.OpenCC('s2twp')
# 左邊是 OpenCC 產出的詞，右邊是台灣車用／UI 慣用說法
FIXES = [
  ("攝像頭", "鏡頭"),
  ("資料線", "傳輸線"),
  ("點選進入", "點擊進入"),
  ("車道居中", "車道置中"),
  ("引數", "參數"),
]


def s2tw(text: str) -> str:
  out = _cc.convert(text)
  for a, b in FIXES:
    out = out.replace(a, b)
  return out
