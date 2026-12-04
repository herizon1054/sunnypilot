# opview 與 ACC 加速度控制器（accel_controller）移植說明 — sunnypilot-XL-devtest261204

來源：`openpilot-master-dev`（opview comma 端、accel_personality）＋ `opview-main`（App 與 `docs/comma_reference` 參考實作）
目標：`sunnypilot-XL-devtest261204-20.6os-tl`

本文件可單獨分享給其他 fork 開發者。「與 master-dev 不同（刻意）」的地方都在第 4 節列出。

---

## 1. ACC 加速度控制器（AccelPersonalityController）

### 作用
只限制 **巡航分支**（`a_cruise`，也就是往設定速度加速的那一段）的最大加速度，分成 運動 / 標準 / 節能 三種。
接近設定速度時，上限在 `RAMP_OFF_RANGE`（3 m/s）內線性遞減。跟車、停車、煞車都不受影響，因為 MPC 的跟車與 e2e 分支沒有改。

### 檔案
| 檔案 | 內容 |
|---|---|
| `openpilot/sunnypilot/selfdrive/controls/lib/accel_personality/{__init__,accel_controller}.py` | 與 master-dev 相同（只在檔尾補換行） |
| `openpilot/sunnypilot/selfdrive/controls/lib/longitudinal_planner.py` | 建立 `self.accel_controller`，新增 `get_accel(v_ego)`（未啟用時回傳 `None`）；`update()` 呼叫 `accel_controller.update(sm)`；`longitudinalPlanSP.accelPersonality` 發佈目前模式 |
| `openpilot/selfdrive/controls/lib/longitudinal_planner.py` | `get_cruise_accel` 之後：`max_accel` 不是 `None` 時，`a_cruise = clip(a_cruise, ACCEL_MIN, max_accel)` |
| `openpilot/cereal/custom.capnp` | `LongitudinalPlanSP` 內 `accelPersonality @9 :AccelerationPersonality;`，`enum AccelerationPersonality { sport @0; normal @1; eco @2; }` |
| `openpilot/common/params_keys.h` | `AccelPersonality`（INT，預設 `"1"` = normal）、`AccelPersonalityEnabled`（BOOL，預設 `"0"`），兩者都是 `PERSISTENT \| BACKUP` |
| `openpilot/selfdrive/ui/sunnypilot/layouts/settings/cruise.py` | tici/tizi 設定 → 巡航：「ACC 加速度控制」開關＋「加速風格」三段按鈕 |
| `openpilot/sunnypilot/sunnylink/settings_ui_src/pages/cruise.yaml` → `settings_ui.json` | sunnylink：新增 `accel_personality` 區段（放在 `speed_limits` 之前），需要 `has_longitudinal_control` |

### UI 行為
- 「ACC 加速度控制」只有在 sunnypilot 縱向控制可用時才能開啟。不能用時，說明文字前面會加上「此功能需啟用 sunnypilot 縱向控制」。
- 「加速風格」只在開關開啟時顯示。按鈕索引 0/1/2 分別對應 capnp enum 的 sport/normal/eco，與參數值一致。

---

## 2. opview（comma 端）

### 架構
| 元件 | 說明 |
|---|---|
| `openpilot/system/opview/`（common.py、stream.py、tests） | **共用模組**，與 opview-main `docs/comma_reference/shared` 逐位元組相同（md5 已比對）。**不要針對分支修改**，升級時整包覆蓋 |
| `openpilot/sunnypilot/opview/opviewd.py` | :5088 HTTP。提供 `/api/init`、`/api/models`（讀寫 `CarPlatformBundle`）、`/api/experimental_mode`、`/api/auto_hold` |
| `openpilot/system/webrtc/webrtcd.py` | 合併 opview 版本。監聽 `0.0.0.0`；區網來源只有在 `opview_enabled()` 時才放行，否則回 403；`parse_stream_request` 轉換 opview 的請求格式；opview session 沒有 300 秒逾時、`bind_address=None`；新連線會送 `connectionReplaced` 給舊的 opview session；用 `mallopt` 限制 arena，並在 session 結束後 `malloc_trim` |
| `openpilot/system/webrtc/device/messaging.py` | `CerealOutgoingMessageProxy(opview=True)` 走 `_update_opview()`：每個 service 個別編碼、健康訊息、壅塞退避（只看 `send()` 回傳值，**不呼叫** `buffered_amount()`）；opviewDebug data channel 使用 `OpviewDebugLinkLdc` |
| `openpilot/system/loggerd/loggerd.h` | `livestream_width/height()` 加上 `TICI` case，與 TIZI 相同（1152x720）。comma 3 也限制在 720p |
| `openpilot/system/loggerd/encoderd.cc` | `--stream` 只為 opview 而跑（`OpviewEnabled` 開啟且 `IsLiveStreaming` 未開啟）時，**延後**車內鏡頭編碼器，等 sunnylink/athena 開始 livestream 才補開 |
| `openpilot/system/manager/process_config.py` | `stream_encoderd`、`webrtcd` 的條件加上 `opview`（onroad 且已啟用）；新增 `opviewd`（只要啟用，offroad 也會跑） |
| `openpilot/selfdrive/selfdrived/selfdrived.py` | `ignored_processes` 加上 `webrtcd`、`stream_encoderd`、`opviewd`：opview 當掉不會擋住啟用 |
| `openpilot/selfdrive/car/card.py` | opview Auto Hold 按鈕：10 Hz 讀 `OpviewAutoHoldPaused`、寫 `OpviewAutoHoldState`（bit0 可用、bit1 暫停、bit2 保持中）。暫停中每次 `CI.apply` 前把 carcontroller 的 brake hold 狀態機歸零。車速超過 30 km/h 自動恢復 |
| `openpilot/common/params_keys.h` | `OpviewEnabled`（`PERSISTENT \| BACKUP`，預設關）、`OpviewAutoHoldPaused`、`OpviewAutoHoldState` |

### 開啟方式（三處同一個參數 `OpviewEnabled`）
- **tici/tizi**：設定 → 開發者 →「啟用 opview」（在 copyparty 之後）
- **mici**：設定 → developer → 最後一個大按鈕「啟用 opview」。開發者頁換成 `DeveloperLayoutMiciSP`，用按鈕文字 `developer` 找，不依賴位置
- **sunnylink**：開發者 → 進階服務 →「Enable opview」

開啟後，手機與 comma 連到同一個網路（例如手機熱點），在 opview App 輸入 comma 的 IP 即可。

---

## 3. 翻譯

新增字串的簡體（`app_zh-CHS.po`）與繁體（`app_zh-CHT.po`）各 10 筆，都直接附加在檔尾，不重排原有檔案：

| msgid | 繁體 | 簡體 |
|---|---|---|
| Enable opview / enable opview | 啟用 opview | 启用 opview |
| （opview 說明） | 將道路影像與行車資料串流到同一網路…… | 将道路画面与行车数据串流到同一网络…… |
| ACC Acceleration Control | ACC 加速度控制 | ACC 加速度控制 |
| （加速控制說明） | 限制 sunnypilot 加速到設定巡航速度時的力道…… | 限制 sunnypilot 加速到设定巡航速度时的力道…… |
| Acceleration Personality | 加速風格 | 加速风格 |
| Sport / Normal / Eco | 運動 / 標準 / 節能 | 运动 / 标准 / 节能 |
| Sport: quickest. … | 運動：最快。標準：均衡。節能：最柔和、最省油。 | 运动：最快。标准：均衡。节能：最柔和、最省油。 |

sunnylink 網頁端的 `settings_ui.json` 本身沒有翻譯機制（Jetlink 區段也一樣），標題維持英文。

---

## 4. 與 master-dev 不同的地方（刻意）

1. **`accelPersonality @9`（master-dev 是 `@8`）**：XL 的 `LongitudinalPlanSP @8` 已經被上游欄位佔用，capnp 只能往後追加。log 與 master-dev 的 rlog **不互通**這個欄位。
2. **加速控制 UI 加上條件**：master-dev 一律顯示。XL 只有在縱向控制可用時才能開，模式按鈕也只在開啟時顯示，另外補了說明文字。
3. **webrtcd 合併在 XL 較新的上游上**：保留 XL 的 raw 模式與 `device/bitrate.py`、`device/messaging.py` 模組結構，只加入 opview 分支。
4. **沒有隱私模式**：master-dev 的 webrtcd 依賴 `openpilot.sunnypilot.privacy`，XL 沒有這個模組。改成 `allow_driver_camera=True`，否則 webrtcd 一啟動就會 ImportError。PrivacyMode 相關的 loggerd 修改（`.record`、`.include_audio`）與 `dm_vision` **沒有移植**。
5. **Auto Hold 的旗標用 `getattr` 讀**：XL 的 opendbc 子模組是 sunnypilot 上游，**沒有** candy 的 `SP_AUTO_BRAKE_HOLD` 與 carcontroller 的 `_brake_hold_state`。這種情況下 `OpviewAutoHoldState` 一直是 0，opview 會顯示 Auto Hold 不可用，也不會每 0.1 秒丟例外。之後若換成有 Auto Brake Hold 的 opendbc，就會自動生效。
6. **mici「啟用 opview」標題在建立時用 `tr()` 翻譯**：XL 的 mici `BigButton` 不會自動翻譯標題。切換語言後要重開 UI 才會更新。master-dev 的 mici 隱私模式按鈕沒有移植。
7. **`pyproject.toml` 加上 per-file-ignores**：`system/opview/stream.py` 忽略 TID251，`tests/test_opview_shared.py` 忽略 C420。這樣共用模組不用為了通過 XL 的 ruff 規則而修改。
8. **process_config 不含 master-dev 其他差異**（loggerd/micd/dmonitoring 開關、bridge、modem、locationd_llk、tdx 等），只加入 opview 的三個行程條件。

---

## 5. 驗證

- `py_compile`、ruff（repo 的 pyproject）：全部通過
- 新增與修改檔案的 `openpilot.*` 匯入都能在 XL 找到（因此抓到上面第 4 點的 privacy 問題）
- capnp：`custom.LongitudinalPlanSP.accelPersonality` 能載入並寫入
- pytest（PC 上用假的 Params/msgq，因為沒有編譯原生模組）：
  - `system/opview/tests` 與 `sunnypilot/opview/tests`：31 passed、1 skipped
  - `system/webrtc/tests/test_opview.py`：21 passed
- sunnylink：`compile_settings_ui.py --check` 一致，`validate_settings_ui.py` 10/10 PASS
- 上車前要重新編譯：`params_keys.h`、`encoderd.cc`、`loggerd.h`、`custom.capnp` 都有改，需要完整 `scons`

## 6. 升級注意

- `system/opview/` 必須與 opview-main 的 `docs/comma_reference/shared` 保持完全相同，升級時整包覆蓋
- 上游若在 `LongitudinalPlanSP` 用掉 `@9`，`accelPersonality` 要改號，並同步檢查 App 與工具
