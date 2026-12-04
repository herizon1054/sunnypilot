import asyncio
import json
import logging
import time
from typing import Any

import capnp

from openpilot.cereal import messaging
from openpilot.system.opview.stream import OPVIEW_BACKOFF_S, OpviewDebugLinkLdc, OpviewOutgoing


class CerealOutgoingMessageProxy:
  """主通道（label "data"）送出迴圈。
  sunnylink / athena：與上游相同（JSON 整筆 to_dict()，或 raw 模式送 capnp bytes）。
  opview：訊息內容由共用模組 OpviewOutgoing 組裝（精簡 modelV2 / 欄位、33 Hz、雷達點、eGPU、Auto Hold、除錯通道）；
  這裡只負責 libdatachannel 的壅塞判斷——只看 send() 的回傳值（False = 進了緩衝佇列，之後暫停 OPVIEW_BACKOFF_S）。
  刻意「不」呼叫 buffered_amount()：實車 rlog 顯示呼叫後 webrtcd 事件迴圈卡死，約 12 秒後 SIGSEGV（見共用模組註解）。"""

  def __init__(self, services: list[str], enabled: bool = True, raw: bool = False, opview: bool = False):
    self.logger = logging.getLogger("webrtcd")
    self.services = list(services)
    self.raw = raw and not opview
    if self.raw:
      self.socks = [messaging.sub_sock(s) for s in self.services]
    else:
      self.sm = messaging.SubMaster(self.services)
    self.channels = []
    self._enabled = enabled
    # opview（只作用在 opview session）
    self.skipped = 0
    self.congested_since: float | None = None
    self.backoff_until = 0.0
    self.opview: OpviewOutgoing | None = OpviewOutgoing(self.services, OpviewDebugLinkLdc) if opview else None
    # 專業模式除錯通道（StreamSession 接到 "opviewDebug" 通道時 attach）
    self.debug = self.opview.debug if self.opview is not None else None

  # opview 測試 / 工具用的屬性（實際狀態在 OpviewOutgoing）
  @property
  def out_names(self) -> dict[str, str]:
    return self.opview.out_names if self.opview is not None else {}

  @property
  def last_sent(self) -> dict[str, float]:
    return self.opview.last_sent if self.opview is not None else {}

  def add_channel(self, channel):
    self.channels.append(channel)

  def enable(self, enable: bool):
    self._enabled = enable

  def to_json(self, msg_content: Any):
    if isinstance(msg_content, capnp._DynamicStructReader):
      msg_dict = msg_content.to_dict()
    elif isinstance(msg_content, capnp._DynamicListReader):
      msg_dict = [self.to_json(msg) for msg in msg_content]
    elif isinstance(msg_content, bytes):
      msg_dict = msg_content.decode()
    else:
      msg_dict = msg_content

    return msg_dict

  def update_raw(self):
    for sock in self.socks:
      for dat in messaging.drain_sock_raw(sock):
        for channel in self.channels:
          if channel.is_open() and len(dat) <= channel.max_message_size():
            channel.send(dat)

  def update(self):
    if self.raw:
      self.update_raw()
      return

    # this is blocking in async context...
    self.sm.update(0)
    if self.opview is not None:
      self._update_opview()
      return
    for service, updated in self.sm.updated.items():
      if not updated:
        continue
      msg_dict = self.to_json(self.sm[service])
      mono_time, valid = self.sm.logMonoTime[service], self.sm.valid[service]
      outgoing_msg = {"type": service, "logMonoTime": mono_time, "valid": valid, "data": msg_dict}
      encoded_msg = json.dumps(outgoing_msg).encode()
      for channel in self.channels:
        if not channel.is_open():
          continue
        channel.send(encoded_msg)

  def _update_opview(self):
    assert self.opview is not None and self.debug is not None
    now = time.monotonic()
    debug = self.debug
    if debug.active:
      debug.note_loop(now)
      debug.tick(now)
    open_channels = [ch for ch in self.channels if ch.is_open()]
    if not open_channels:
      return
    # 除錯通道狀態走主通道（除錯通道斷掉 / 卡住時手機仍看得到原因）
    health = debug.health(now)
    if health is not None:
      for channel in open_channels:
        channel.send(health)
    n_updated = sum(1 for updated in self.sm.updated.values() if updated)
    if now < self.backoff_until:
      self.skipped += n_updated
      debug.note_skipped(n_updated)
      return
    if self.congested_since is not None:
      self.logger.warning("opview data channel recovered after %.1fs, dropped %d messages", now - self.congested_since, self.skipped)
      self.congested_since = None
      self.skipped = 0

    for service, updated in self.sm.updated.items():
      if not updated:
        continue
      enc = self.opview.encode(self.sm, service, now)
      if enc is None:
        continue
      sent_now = True
      for channel in open_channels:
        if channel.send(enc[1]) is False:
          sent_now = False
      if not sent_now:
        # 已進入緩衝佇列：這一筆仍會送達，之後暫停一下讓佇列消化
        self.backoff_until = now + OPVIEW_BACKOFF_S
        if self.congested_since is None:
          self.congested_since = now
          self.logger.warning("opview data channel congested, backing off %.1fs", OPVIEW_BACKOFF_S)
          debug.note_congested()
        return

  async def run(self):
    while True:
      if not self._enabled:
        await asyncio.sleep(0.01)
        continue
      try:
        self.update()
      except Exception:
        self.logger.exception("Cereal outgoing proxy failure")
      await asyncio.sleep(0.01)


class CerealIncomingMessageProxy:
  def __init__(self, pm: messaging.PubMaster):
    self.pm = pm

  def send(self, message: bytes | str):
    msg_json = json.loads(message)
    msg_type, msg_data = msg_json["type"], msg_json["data"]
    size = None
    if not isinstance(msg_data, dict):
      size = len(msg_data)

    msg = messaging.new_message(msg_type, size=size)
    setattr(msg, msg_type, msg_data)
    self.pm.send(msg_type, msg)


class DynamicPubMaster(messaging.PubMaster):
  def __init__(self, *args, **kwargs):
    super().__init__(*args, **kwargs)
    self.lock = asyncio.Lock()

  async def add_services_if_needed(self, services):
    async with self.lock:
      for service in services:
        if service not in self.sock:
          self.sock[service] = messaging.pub_sock(service)
