#!/usr/bin/env python3
"""產生 openpilot/system/ui/lib/zh_convert_table.py：寫死在程式裡的簡體 UI 文字 → 繁體（台灣）。

用法：gen_zh_table.py <repo 根目錄> <輸出檔>
"""
import json
import os
import re
import sys
import tokenize
from collections import defaultdict

sys.path.insert(0, os.path.dirname(__file__))
from zh_tw import s2tw

SOURCES = [
  'openpilot/selfdrive/selfdrived/events.py',
  'openpilot/sunnypilot/selfdrive/selfdrived/events.py',
  'openpilot/sunnypilot/selfdrive/selfdrived/events_base.py',
  'openpilot/selfdrive/selfdrived/alerts_offroad.json',
  'openpilot/selfdrive/ui/sunnypilot/onroad/developer_ui/elements.py',
  'openpilot/selfdrive/ui/widgets/setup.py',
]
RUN = re.compile(r'[　-〿一-鿿＀-￯]+')
HAN = re.compile(r'[一-鿿]')
# 一簡對多繁的字不做逐字備援（例如 干→干/乾/幹、发→發/髮、后→后/後），只靠詞組表
AMBIGUOUS = set('干发后只里面台系复制历范冲表斗松板钟准云丑出余汇尽卷困注苏谷吁征几郁')


def json_strings(obj, out: list[str]) -> None:
  if isinstance(obj, dict):
    for value in obj.values():
      json_strings(value, out)
  elif isinstance(obj, list):
    for value in obj:
      json_strings(value, out)
  elif isinstance(obj, str):
    out.append(obj)


def source_strings(root: str) -> list[str]:
  texts: list[str] = []
  string_tokens = {tokenize.STRING, getattr(tokenize, 'FSTRING_MIDDLE', -1)}
  for rel in SOURCES:
    path = os.path.join(root, rel)
    if path.endswith('.json'):
      with open(path, encoding='utf-8') as f:
        json_strings(json.load(f), texts)
      continue
    with open(path, 'rb') as f:
      texts.extend(tok.string for tok in tokenize.tokenize(f.readline) if tok.type in string_tokens)
  return texts


def main(root: str, out: str) -> None:
  runs = sorted({r for t in source_strings(root) for r in RUN.findall(t) if HAN.search(r)})
  phrases = {r: s2tw(r) for r in runs}
  phrases = {k: v for k, v in phrases.items() if k != v}

  # 逐字備援：只收在所有詞組轉換中都轉成同一個字的字
  seen: dict[str, set[str]] = defaultdict(set)
  for r in runs:
    t = s2tw(r)
    if len(t) == len(r):
      for a, b in zip(r, t, strict=True):
        if HAN.match(a):
          seen[a].add(b)
  chars = {a: next(iter(bs)) for a, bs in sorted(seen.items())
           if len(bs) == 1 and next(iter(bs)) != a and a not in AMBIGUOUS}

  with open(out, 'w', encoding='utf-8') as f:
    f.write('# 自動產生（tools/zh_convert/gen_zh_table.py，OpenCC s2twp + 台灣用語修正）：寫死在程式裡的簡體 UI 文字 → 繁體。\n')
    f.write('# 來源：' + '、'.join(SOURCES) + '\n')
    f.write('# 上述檔案的中文有增改時重新產生；未收錄的片段會退回逐字轉換（CHARS）。\n')
    f.write('# ruff: noqa: E501\n')
    f.write('PHRASES: dict[str, str] = {\n')
    for k, v in phrases.items():
      f.write(f'  {k!r}: {v!r},\n')
    f.write('}\n\nCHARS: dict[str, str] = {\n')
    for k, v in chars.items():
      f.write(f'  {k!r}: {v!r},\n')
    f.write('}\n')
  print(f'{len(runs)} runs, {len(phrases)} phrases, {len(chars)} chars')


if __name__ == '__main__':
  main(sys.argv[1], sys.argv[2])
