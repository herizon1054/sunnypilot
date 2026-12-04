"""
sunnypilot (sp261201) 的 Jetlink 轉接模組。

Jetlink 不會 import openpilot；所有 openpilot 的 import 都集中在這裡，
每一條 hook 都經由本模組呼叫 Jetlink（docs/porting.md "The adapter module"）。

manager 匯入本模組來建立行程清單，並以 jetlinkd（gadget owner）身分執行 main()，
因此「模組頂層只能 import 標準函式庫」。

與 zoompilot / jetlink porting.md 的差異（刻意）：
  1. IN_CONTROL_SERVICES 加上 carControlSP，engaged() 把 MADS（含暫停）視為在控制中，
     與 zoompilot 的 `self.enabled or self.mads.enabled` 相同規則。
  2. action_function() 只做呼叫簽名的轉接：sunnypilot modeld_v2 會多傳一個 blendful 參數，
     stock 的 get_action_from_model 不收這個參數，直接呼叫會 TypeError。轉接後大模型的
     加速度／曲率計算與 zoompilot 完全相同（stock get_action_from_model，不套 blendful）。
  3. Wi-Fi 模式（JetlinkLink=3）的連線位址可由開發者在 UI 設定（JetlinkWifiHost），
     上游固定為 iPhone 熱點 172.20.10.1:5599。實作方式是覆寫 jetlink 模組常數 WIFI_DIAL
     （apply_wifi_dial），屬於對 jetlink 內部的修補，升級 jetlink 時要重新確認。
  4. 未設定 KEYS.big_model / KEYS.catalog：大模型清單與選擇由外部裝置（Jetson / App）決定，
     sunnypilot 的 chestnut 模型管理員不接手 Jetlink 的模型。
"""
import functools
import os
import sys

API = 4              # 本轉接模組對應的 jetlink.openpilot API 版本（jetlink v0.10.x）
OWNER = 'jetlinkd'   # manager 中 gadget owner 的行程名稱

# JetlinkLink 的值：0 關閉、1 USB（Jetson / PC / Mac / Android）、2 iOS（iPhone / iPad 傳輸線）、3 Wi-Fi（開發者）
MODE_NAMES = ('off', 'usb', 'ios', 'wifi')
PORT_MODES = (1, 2)   # 會佔用 comma USB-C 連接埠（ADB 必須關閉）的模式
WIFI_MODE = 3
DEFAULT_WIFI_HOST = '172.20.10.1'
DEFAULT_WIFI_PORT = 5599


# -- 不需要 jetlink 的參數讀取（標準函式庫） ------------------------------------------------

def _params_dir() -> str:
  # 與 params.cc / jetlink Stock.params_dir() 相同的規則
  prefix = os.environ.get('OPENPILOT_PREFIX', '')
  root = os.environ.get('PARAMS_ROOT') or ('/data/params' if os.path.isfile('/AGNOS') else
                                           os.path.expanduser(f'~/.comma{prefix}/params'))
  return os.path.join(root, os.environ.get('OPENPILOT_PREFIX', 'd'))


def _read_param(key: str) -> str | None:
  try:
    with open(os.path.join(_params_dir(), key)) as f:
      return f.read().strip()
  except OSError:
    return None


def link_mode() -> int:
  """JetlinkLink 的整數值；未設定或讀不到時為 0。"""
  try:
    value = int(_read_param('JetlinkLink') or 0)
  except ValueError:
    return 0
  return value if 0 <= value < len(MODE_NAMES) else 0


def link_on() -> bool:
  """Jetlink 設定，以檔案讀取，所以完全沒有 jetlink 也能用。"""
  return link_mode() != 0


def link_holds_port() -> bool:
  """設定是否佔用 USB-C 連接埠（USB / iOS），此時 ADB 必須關閉。Wi-Fi 不佔用。"""
  return link_mode() in PORT_MODES


def parse_wifi_host(text: str | None) -> tuple[str, int] | None:
  """'host' 或 'host:port' -> (host, port)；格式不對回傳 None。"""
  if not text:
    return None
  text = text.strip()
  host, sep, port_text = text.rpartition(':')
  if not sep:
    host, port_text = text, str(DEFAULT_WIFI_PORT)
  host = host.strip().strip('[]')
  if not host or any(c.isspace() for c in host):
    return None
  try:
    port = int(port_text)
  except ValueError:
    return None
  if not 0 < port < 65536:
    return None
  return host, port


def wifi_dial() -> tuple[str, int]:
  """Wi-Fi 模式下 modeld 要撥號的位址（JetlinkWifiHost），預設 iPhone 熱點。"""
  return parse_wifi_host(_read_param('JetlinkWifiHost')) or (DEFAULT_WIFI_HOST, DEFAULT_WIFI_PORT)


def apply_wifi_dial() -> tuple[str, int]:
  """把 JetlinkWifiHost 套用到 jetlink 的 WIFI_DIAL 常數（刻意的修補，見模組說明 3）。
  interface 先改，之後才 import 的 joining 會拿到新值；已經 import 的 status / joining 一起改。
  永不拋例外。"""
  dial = wifi_dial()
  for name in ('jetlink.openpilot.interface', 'jetlink.openpilot.status', 'jetlink.openpilot.joining'):
    module = sys.modules.get(name)
    if module is None and name == 'jetlink.openpilot.interface':
      try:
        import jetlink.openpilot.interface as module
      except Exception:
        module = None
    if module is not None and hasattr(module, 'WIFI_DIAL'):
      try:
        module.WIFI_DIAL = dial
      except Exception:
        pass
  return dial


# -- 轉接類別（延遲定義，頂層不需要 jetlink） ------------------------------------------------

@functools.cache
def _adapter_class():
  from jetlink.openpilot.stock import Stock

  class Adapter(Stock):
    """sunnypilot sp261201。路徑與 stock 0.11 相同（openpilot/ 子目錄佈局），只覆寫不同處。"""

    # MADS：carControlSP.mads.enabled（暫停中也算），與 zoompilot 相同的換模型時機規則
    IN_CONTROL_SERVICES = ('carState', 'carControl', 'selfdriveState', 'carControlSP')

    def engaged(self, sm) -> bool:
      if super().engaged(sm):
        return True
      return bool(sm['carControlSP'].mads.enabled)

    def action_function(self):
      # sunnypilot modeld_v2 以 model.get_action_from_model(..., blendful) 呼叫；
      # 大模型使用 stock 的 action function，blendful 不套用在大模型上（刻意的差異）
      base = super().action_function()

      def get_action_from_model(model_output, prev_action, lat_action_t, long_action_t, v_ego, blendful=None):
        return base(model_output, prev_action, lat_action_t, long_action_t, v_ego)
      return get_action_from_model

    def camera_clients(self):
      """提早 warp（v0.10.3+）：Jetlink 自己的 VisionIPC client，(main, extra) 與 modeld 配對方式相同。
      modeld 環境變數 JETLINK_AHEAD=0 可關閉。"""
      import time
      from msgq.visionipc import VisionIpcClient
      from openpilot.cereal.visionipc import VisionStreamType
      available = VisionIpcClient.available_streams('camerad', False)
      if not available:
        return None
      kinds = [VisionStreamType.VISION_STREAM_WIDE_ROAD]
      if VisionStreamType.VISION_STREAM_NARROW_ROAD in available:
        kinds.insert(0, VisionStreamType.VISION_STREAM_NARROW_ROAD)
      clients = [VisionIpcClient('camerad', kind, True) for kind in kinds]
      end = time.monotonic() + 5.0
      for client in clients:
        while not client.connect(False):
          if time.monotonic() > end:
            return None
          time.sleep(0.05)
      return clients[0], clients[-1]

  return Adapter


def adapter():
  return _adapter_class()()


def owner_config():
  return _adapter_class().owner_config()


def main():
  _adapter_class().main()


def _cloudlog():
  from openpilot.common.swaglog import cloudlog
  return cloudlog


class _NoJetlink:
  """沒有可用的 jetlink checkout 時的 hooks：每一個都當作連線關閉。"""
  def __init__(self, why):
    self._why = why

  def should_run(self, started, params, CP):
    return False

  def status(self):
    return None

  def reason(self):
    return self._why if link_on() else None

  def prepare(self, chestnut):
    return False

  def attach(self, model, small, cam_w, cam_h):
    return model

  def handed_over(self, model):
    return False

  def state(self, model):
    return 'none'

  def shutdown_step(self, should_shutdown, reason=''):
    return should_shutdown

  def runtime(self):
    return None

  def swap_events(self, tick_s):
    return None


@functools.cache
def hooks():
  """每個 hook 行呼叫的物件，每個行程一個。永不拋例外。"""
  try:
    from jetlink.openpilot.hooks import Hooks
    result = Hooks(API, adapter, link_on=link_on, log=_cloudlog)
  except Exception as e:
    try:
      from jetlink.openpilot.hooks import Off
    except Exception:
      return _NoJetlink(f"jetlink is missing: {e}")
    result = Off(str(e), link_on=link_on)
  try:
    apply_wifi_dial()
  except Exception:
    pass
  return result


def should_run(started, params, CP) -> bool:
  return hooks().should_run(started, params, CP)
