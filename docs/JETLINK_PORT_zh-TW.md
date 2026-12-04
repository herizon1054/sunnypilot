# Jetlink 移植說明（sunnypilot-sp261201／XL-devtest261204）

本文件說明把 zoompilot 的 Jetlink（v0.10.4，fork API 4）移植進 sunnypilot-sp261201 的內容。範圍包含：核心整合、TICI（comma 3X 大螢幕 raylib UI）的 Jetlink 介面、sunnylink 遠端設定，以及開發者用的 Wi-Fi 連線。

Jetlink 會在連接到 comma 的外部裝置上執行 openpilot 的大型駕駛模型。外部裝置可以是 Jetson、Linux PC、Mac、Android，或 iPhone／iPad。如果駕駛中連線中斷或延遲過高，modeld 會自動交回小模型繼續駕駛。

---

## 1. 檔案清單

### 新增

| 路徑 | 說明 |
| --- | --- |
| `jetlink_repo/` | Jetlink v0.10.4 套件（`jetlink/`、`LICENSE`、`pyproject.toml`、`README.md`、`CHANGELOG.md`）。以 vendor 方式放入，不使用 submodule：release 流程不允許 gitlink。 |
| `openpilot/jetlink_adapter.py` | Fork 轉接模組。所有 openpilot 端的 import 都集中在這裡，每一條 hook 都經過它。頂層只 import 標準函式庫。 |
| `docs/JETLINK_PORT_zh-TW.md` | 本文件。 |

### 修改

| 路徑 | 修改內容 |
| --- | --- |
| `launch_chffrplus.sh` | 建立 `jetlink -> jetlink_repo/jetlink` 連結。在 AGNOS 上，連線模式為 USB／iOS 時，開機即切斷 USB-C 供電（`jetlink-root.sh boot`）。 |
| `.gitignore` | 忽略 `/jetlink` 連結。 |
| `pyproject.toml` | ruff／ty 排除 `jetlink_repo`（jetlink 套件依自己的規則 lint）；ty 的 extra-paths 加入 `jetlink_repo`。 |
| `openpilot/common/params_keys.h` | 新增 7 個 param（見第 2 節）。**需要重新編譯 params 函式庫**。 |
| `openpilot/selfdrive/selfdrived/alerts_offroad.json` | 新增 `Offroad_JetlinkUnavailable`。 |
| `openpilot/cereal/custom.capnp` | `OnroadEventSP.EventName` 新增 `jetlinkOffer @26`、`jetlinkLinkLost @27`（只在尾端追加，與舊 log 相容）。 |
| `openpilot/system/manager/process.py` | 新增 `RestartingPythonProcess`：行程死掉後，下一輪會自動重啟。 |
| `openpilot/system/manager/process_config.py` | 新增 `jetlinkd`（gadget owner）。只要連線設定不是關閉就會執行。 |
| `openpilot/selfdrive/modeld/modeld.py` | stock modeld 的 hook：chestnut 判斷、`prepare`／`attach`、`frame_drop_ratio`、`handed_over`。 |
| `openpilot/sunnypilot/modeld_v2/modeld.py` | 與 stock modeld 相同的 hook。另外，`action_t` 改為一律提供（大模型需要這個輸入）。 |
| `openpilot/sunnypilot/modeld_v2/camera_offset_helper.py` | 相機偏移平滑值接近目標（1 mm 內）時直接吸附到目標，讓轉換矩陣停止抖動，early warp 才能命中。 |
| `openpilot/selfdrive/selfdrived/selfdrived.py` | 加入 swap events（offer／link_lost／no_entry／chime／settling）。processNotRunning 排除 `jetlinkd`。 |
| `openpilot/sunnypilot/selfdrive/selfdrived/events.py` | `jetlinkOffer`、`jetlinkLinkLost` 的警示內容（簡體中文，與 fork 既有文字一致）。 |
| `openpilot/system/hardware/hardwared.py` | 關機時一併讓 Jetson 關機（最多等 30 秒）、加上 offroad 警示，並在 USB／iOS 模式下強制關閉 ADB。 |
| `openpilot/selfdrive/ui/ui_state.py` | 每次 params refresh（約 5 Hz）讀取一次 Jetlink status。chestnut 圖示改由 Jetlink 狀態驅動，並新增 `ChestnutState.WAITING`。 |
| `openpilot/selfdrive/ui/sunnypilot/layouts/settings/models.py` | TICI「模型」頁的 Jetlink 區段：模式選擇、狀態列、iPhone 充電。 |
| `openpilot/selfdrive/ui/sunnypilot/layouts/settings/developer.py` | TICI「開發者」頁：Jetlink Wi-Fi（開發者）開關、Wi-Fi 位址編輯。USB／iOS 模式下停用 ADB 開關。 |
| `openpilot/selfdrive/ui/sunnypilot/layouts/sidebar.py` | WAITING 狀態顯示為緩慢呼吸的綠色 chestnut 圖示。 |
| `openpilot/selfdrive/ui/sunnypilot/model_info.py` | Jetlink 顯示中時，`big_model_state()` 不把 Jetlink 的狀態算到 chestnut 槽位上。 |
| `openpilot/selfdrive/ui/sunnypilot/onroad/developer_ui/elements.py` | 開發者 UI 的 eGPU 欄位顯示 Jetlink 模型名稱與連線方式，新增「待切換」狀態。 |
| `openpilot/selfdrive/ui/translations/app_zh-CHT.po`、`app_zh-CHS.po` | 新增的 UI 字串。 |
| `openpilot/sunnypilot/sunnylink/settings_ui_src/pages/developer.yaml` | sunnylink「Developer」頁新增 Jetlink 區段。 |
| `openpilot/sunnypilot/sunnylink/settings_ui.json` | 由 `compile_settings_ui.py` 重新產生，已通過 `--check`。 |

---

## 2. Params

| Key | 型別／旗標 | 說明 |
| --- | --- | --- |
| `JetlinkLink` | INT，PERSISTENT\|BACKUP，預設 0 | 0 關閉；1 USB（Jetson／PC／Mac／Android）；2 iOS（iPhone／iPad 傳輸線）；3 Wi-Fi（開發者） |
| `JetlinkProgress` | JSON，CLEAR_ON_MANAGER_START | 準備與加入過程的進度，UI 讀取 |
| `JetlinkSpec` | JSON，PERSISTENT | 已建置模型的記錄。必須跨重開機保留，否則每次行駛都要重建數分鐘 |
| `JetlinkChargePhone` | BOOL，PERSISTENT\|BACKUP | iOS 模式下讓 iPhone 由 comma 充電 |
| `Offroad_JetlinkUnavailable` | JSON | offroad 警示 |
| `JetlinkWifiDev` | BOOL，PERSISTENT\|BACKUP | **本移植新增**：開發者 Wi-Fi 開關 |
| `JetlinkWifiHost` | STRING，PERSISTENT\|BACKUP，預設 `172.20.10.1:5599` | **本移植新增**：Wi-Fi 模式的撥號位址 |

---

## 3. 刻意的差異（與 zoompilot／jetlink porting.md 不同之處）

1. **Wi-Fi 對開發者開放，位址可自訂（與 zoompilot 不同）。** 上游的 Wi-Fi 模式（3）只能用 SSH 設定，而且位址寫死為 iPhone 熱點 `172.20.10.1:5599`。本移植的做法：
   - 在「開發者」頁打開「Jetlink Wi-Fi（開發者）」後，「模型 > Jetlink」才會出現 Wi-Fi 選項；
   - `JetlinkWifiHost` 可以填 Android 熱點、家用網路上的 Jetson（server 以 `--listen` 啟動）等位址，預設值仍是 `172.20.10.1:5599`；
   - 實作方式是由 `jetlink_adapter.apply_wifi_dial()` 覆寫 jetlink 模組常數 `WIFI_DIAL`（interface／status／joining）。**這屬於修補 jetlink 內部實作，升級 jetlink 時要確認 `WIFI_DIAL` 仍然存在、用法沒有改變。** 位址維持預設值時，行為與上游完全相同；
   - 關閉開發者開關時，如果目前是 Wi-Fi 模式，連線會被設回「關閉」。
2. **換模型時機（in_control）。** `IN_CONTROL_SERVICES` 加入 `carControlSP`，`engaged()` 把 MADS（含暫停）視為「在控制中」；selfdrived 的 swap events 使用 `self.enabled or self.mads.enabled`。這與 zoompilot 的規則相同。
3. **action function 照 zoompilot。** 大模型使用 stock modeld 的 `get_action_from_model`，計算與 zoompilot 完全相同，不套用 Blendful。轉接層只處理呼叫簽名：sunnypilot modeld_v2 會以 `model.get_action_from_model(..., blendful)` 多傳一個參數，stock 函式不收這個參數，不轉接的話大模型一接手就會 TypeError、modeld 當掉。轉接函式丟掉這個參數後，原封不動呼叫 stock 函式。
4. **模型清單由外部裝置決定。** 沒有設定 `KEYS.big_model`／`KEYS.catalog`，sunnypilot 的 chestnut 模型管理員不接手 Jetlink 的模型，模型在 Jetson 網頁或 Jetlink App 上選擇。「模型」頁原本的 Big Model（chestnut 槽位）維持只給 chestnut 使用。
5. **chime 沿用 `bigModelReady`。** swap 之後的「可以啟用了」提示沿用既有的 `bigModelReady` 事件，沒有另外新增。
6. **ADB 在 hardwared 端強制關閉。** 不論設定來自 UI 還是 sunnylink，只要是 USB／iOS 模式，hardwared 就會把 `AdbEnabled` 設為 False，讓 jetlinkd 能取得 USB gadget。
7. **新增的硬編碼文字使用簡體中文**（事件、開發者 UI、offroad 警示），與 fork 既有文字一致。UI 語言為 zh-CHT 時，這些文字在顯示前自動轉為繁體（見 `docs/ZH_LOCALIZATION_zh-TW.md`）。經 `tr()` 的設定頁文字則依語言檔顯示。

---

## 4. 使用方式

### 一般（USB／iOS）

1. comma 必須由**自己的電源埠**（車用線束）供電，**不可以只靠 USB-C 供電**。
2. 外部裝置依 jetlink 官方指南安裝（Jetson／PC 執行 `install.sh`，Mac／iPhone／Android 安裝 App）。
3. 進入 設定 > 模型 > Jetlink，選擇 USB 或 iOS。畫面會跳出確認視窗，ADB 也會一併關閉。
4. 狀態列會依序顯示：準備中 → 連線中 → 已就緒 → 駕駛中。大模型就緒、而你正在駕駛中時，會出現「Jetlink 大模型已就緒，請完全解除輔助駕駛後再重新啟用以切換」：只有在沒有任何控制時才會切換。
5. 連線中斷時會顯示「Jetlink 連線中斷，已改由小模型繼續駕駛」，系統不會解除控制。

### 開發者 Wi-Fi

1. 設定 > 開發者 > 打開「Jetlink Wi-Fi（開發者）」。
2. 「Jetlink Wi-Fi 位址」輸入 `host` 或 `host:port`（未填連接埠時預設為 5599）。預設 `172.20.10.1:5599` 為 iPhone 個人熱點；其他裝置（Android 熱點、以 `--listen` 啟動的 Jetson／PC）填它在同一網路上的位址。
3. 設定 > 模型 > Jetlink 選擇 Wi-Fi。下一次行駛起生效。
4. Wi-Fi 達不到每幀 50 ms 的時間預算，預期會頻繁交回小模型，**只適合測試**。

### sunnylink

「Developer」頁的「Jetlink」區段可以遠端設定模式（Wi-Fi 選項需要 `JetlinkWifiDev` 為 true）、iPhone 充電與開發者 Wi-Fi 開關。模式與開發者開關僅能在 offroad 時變更。Wi-Fi 位址只能顯示（info），不能遠端修改，因為 sunnylink 沒有文字輸入元件。

---

## 5. 部署注意事項

- **必須重新編譯**：`params_keys.h`（params 函式庫）與 `custom.capnp` 都有變動。開了 prebuilt／Quickboot 的話，請先刪掉 `prebuilt`，再重新 build。
- 第一次在 Jetson 上建置模型需要數分鐘。之後 `JetlinkSpec` 會保留記錄。
- jetlink 會把下載的檔案放在 `Paths.model_root()/jetlink/` 子目錄。sunnypilot 的「清除模型快取」只刪除頂層檔案，所以不會影響到它。
- 早期 warp（v0.10.3+，`camera_clients`）已經啟用。如果想排查問題，可以在 modeld 環境變數設 `JETLINK_AHEAD=0` 把它關掉。

---

## 6. 已驗證／未驗證

已在開發機上驗證：

- jetlink 官方 fork 檢查 `check_seam`：`selfdrive/modeld/modeld.py` 與 `sunnypilot/modeld_v2/modeld.py` 皆無問題。
- `check_fallback`（`_NoJetlink`）無問題。
- 轉接模組頂層只 import 標準函式庫；`owner_config()` 可以正常建立；Wi-Fi 位址解析與 `WIFI_DIAL` 覆寫的行為正確（含 interface 先改、之後才 import 的 joining 也拿到新值）。
- `custom.capnp` 能以 pycapnp 載入，新增的 enum 值為 26 與 27。
- sunnylink `compile_settings_ui.py --check` 與 `validate_settings_ui.py` 全部通過。
- 所有修改過的 Python 檔都通過 `py_compile` 與 ruff（sunnypilot 規則）。
- 翻譯檔能以 potools 正常解析，沒有新增重複的 msgid。

尚未驗證（開發機缺少 submodule 與硬體）：

- 實機上的 UI 渲染、modeld 實際加入與交回、hardwared 關機流程、ADB gadget 釋放。
- `check_adapter` 中的 `in_control()` 部分需要完整的 cereal／opendbc 環境，請在裝置上或完整 checkout 中執行 jetlink 的 `testing.py` 檢查。

---

## 7. 未包含的範圍

- mici（comma 4）的設定頁沒有 Jetlink 區段。不過 mici 的首頁與 HUD chestnut 圖示會透過 `chestnut_state` 自動反映 Jetlink 狀態（WAITING 在 mici HUD 上不顯示）。
- sunnypilot 模型管理員與 Jetlink 模型清單的整合（`lists_big_models`／`big_catalog`）沒有實作，原因見第 3 節第 4 點。

---

## 8. 回復

把 `JetlinkLink` 設為 0 即可完全停用：jetlinkd 不會啟動，每個 hook 都等同「連線關閉」。如果要移除整個移植，請還原上述檔案並刪除 `jetlink_repo/` 與 `openpilot/jetlink_adapter.py`。
