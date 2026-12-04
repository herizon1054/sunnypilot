#!/usr/bin/env python3
"""由 zh-CHS 補齊 zh-CHT 翻譯檔：已有的 zh-CHT 翻譯保留，缺的或空的以 OpenCC s2twp（台灣用語）轉換。"""
import copy
import importlib.util
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from zh_tw import s2tw


def load_potools(translations_dir: str):
  spec = importlib.util.spec_from_file_location('potools', os.path.join(translations_dir, 'potools.py'))
  module = importlib.util.module_from_spec(spec)
  spec.loader.exec_module(module)
  return module


def filled(entry) -> bool:
  return any(entry.msgstr_plural.values()) if entry.is_plural else bool(entry.msgstr)


def main(translations_dir: str) -> None:
  pt = load_potools(translations_dir)
  _, chs = pt.parse_po(os.path.join(translations_dir, 'app_zh-CHS.po'))
  header, cht = pt.parse_po(os.path.join(translations_dir, 'app_zh-CHT.po'))

  source = {}
  for entry in chs:
    if entry.msgid not in source or (not filled(source[entry.msgid]) and filled(entry)):
      source[entry.msgid] = entry

  index = {entry.msgid: i for i, entry in enumerate(cht)}
  kept = converted = 0
  for msgid, entry in source.items():
    if not filled(entry):
      continue
    if msgid in index:
      target = cht[index[msgid]]
      if filled(target):
        kept += 1
        continue
    else:
      target = copy.deepcopy(entry)
      target.msgstr = ''
      target.msgstr_plural = {}
      cht.append(target)
      index[msgid] = len(cht) - 1
    if entry.is_plural:
      target.msgstr_plural = {k: s2tw(v) for k, v in entry.msgstr_plural.items()}
    else:
      target.msgstr = s2tw(entry.msgstr)
    converted += 1

  pt.write_po(os.path.join(translations_dir, 'app_zh-CHT.po'), header, cht)
  print(f'kept={kept} converted={converted} total={len(cht)} filled={sum(filled(e) for e in cht)}')


if __name__ == '__main__':
  main(sys.argv[1])
