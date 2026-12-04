"""
Copyright (c) 2021-, Haibin Wen, sunnypilot, and a number of other contributors.

This file is part of sunnypilot and is licensed under the MIT License.
See the LICENSE.md file in the root directory for more details.
"""
import datetime
import os
from pathlib import Path

from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.selfdrive.ui.layouts.settings.developer import DeveloperLayout
from openpilot.common.hardware import PC
from openpilot.common.hardware.hw import Paths
from openpilot.system.ui.lib.application import gui_app
from openpilot.system.ui.lib.multilang import tr
from openpilot.system.ui.widgets import DialogResult
from openpilot.system.ui.widgets.confirm_dialog import ConfirmDialog
from openpilot.system.ui.widgets.list_view import button_item

from openpilot.system.ui.widgets.confirm_dialog import alert_dialog
from openpilot.system.ui.sunnypilot.widgets.html_render import HtmlModalSP
from openpilot.system.ui.sunnypilot.widgets.input_dialog import InputDialogSP
from openpilot.system.ui.sunnypilot.widgets.list_view import toggle_item_sp, button_item_sp
from openpilot import jetlink_adapter

PREBUILT_PATH = os.path.join(Paths.comma_home(), "prebuilt") if PC else "/data/openpilot/prebuilt"


class DeveloperLayoutSP(DeveloperLayout):
  def __init__(self):
    super().__init__()
    self.error_log_path = os.path.join(Paths.crash_log_root(), "error.log")
    self._is_release_branch: bool = self._is_release or ui_state.params.get_bool("IsReleaseSpBranch")
    self._is_development_branch: bool = ui_state.params.get_bool("IsTestedBranch") or ui_state.params.get_bool("IsDevelopmentBranch")
    self._initialize_items()

    # Jetlink holds the USB-C port in USB / iOS mode, where ADB cannot have it
    self._adb_toggle.action_item.set_enabled(lambda: ui_state.is_offroad() and ui_state.jetlink_link_mode not in jetlink_adapter.PORT_MODES)

    for item in self.items:
      self._scroller.add_widget(item)

  def _initialize_items(self):
    self.show_advanced_controls = toggle_item_sp(tr("Show Advanced Controls"),
                                                 tr("Toggle visibility of advanced sunnypilot controls.<br>This only changes the visibility of the toggles; " +
                                                    "it does not change the actual enabled/disabled state."), param="ShowAdvancedControls")

    self.enable_github_runner_toggle = toggle_item_sp(tr("GitHub Runner Service"), tr("Enables or disables the GitHub runner service."),
                                                      param="EnableGithubRunner")

    self.enable_copyparty_toggle = toggle_item_sp(tr("copyparty Service"),
                                                  tr("copyparty is a very capable file server, you can use it to download your routes, view your logs " +
                                                     "and even make some edits on some files from your browser. " +
                                                     "Requires you to connect to your comma locally via its IP address."), param="EnableCopyparty")

    # opview：手機 App（Android）同網段連線，看道路影像與行車資料；offroad 時可讀寫車型
    self.opview_toggle = toggle_item_sp(tr("Enable opview"),
                                        tr("Streams the road camera and driving data to the opview App (Android) on the same network " +
                                           "(e.g. your phone hotspot). Also lets opview read and set the vehicle while offroad."),
                                        param="OpviewEnabled")

    self.prebuilt_toggle = toggle_item_sp(tr("Quickboot Mode"), "", param="QuickBootToggle", callback=self._on_prebuilt_toggled)

    self.error_log_btn = button_item(tr("Error Log"), tr("VIEW"), tr("View the error log for sunnypilot crashes."), callback=self._on_error_log_clicked)

    # Jetlink over Wi-Fi: for developers, a device running Jetlink that listens on the network (an iPhone's hotspot,
    # a phone app with its developer port on, or a Jetson / PC server started with --listen). Not fast enough for driving.
    self.jetlink_wifi_toggle = toggle_item_sp(tr("Jetlink Wi-Fi (Developer)"),
                                              tr("Offer Wi-Fi in Models > Jetlink: modeld dials the address below over the network " +
                                                 "instead of using the USB-C port, and ADB stays on. For testing only: Wi-Fi does not meet " +
                                                 "the 50 ms frame budget, so expect hand-backs to the small model."),
                                              param="JetlinkWifiDev", callback=self._on_jetlink_wifi_dev)
    self.jetlink_wifi_host_btn = button_item_sp(tr("Jetlink Wi-Fi Address"), tr("EDIT"),
                                                tr("Where modeld dials in Wi-Fi mode, as host or host:port (port 5599 if left out). " +
                                                   "An iPhone's Personal Hotspot is 172.20.10.1. Applies from the next drive."),
                                                callback=self._on_jetlink_wifi_host)

    self.items: list = [self.show_advanced_controls, self.enable_github_runner_toggle, self.enable_copyparty_toggle, self.opview_toggle, self.prebuilt_toggle,
                        self.error_log_btn,
                        self.jetlink_wifi_toggle, self.jetlink_wifi_host_btn,]

  @staticmethod
  def _on_jetlink_wifi_dev(state: bool):
    ui_state.params.put_bool("JetlinkWifiDev", state)
    if not state and jetlink_adapter.link_mode() == jetlink_adapter.WIFI_MODE:
      # Wi-Fi is not offered without the developer toggle: turn the link off rather than leave it hidden
      ui_state.params.put("JetlinkLink", 0, block=True)

  @staticmethod
  def _on_jetlink_wifi_host():
    host, port = jetlink_adapter.wifi_dial()

    def _callback(result: DialogResult, text: str):
      if result != DialogResult.CONFIRM:
        return
      dial = jetlink_adapter.parse_wifi_host(text)
      if dial is None:
        gui_app.push_widget(alert_dialog(tr("Not a valid address. Use host or host:port, e.g. 172.20.10.1:5599")))
        return
      ui_state.params.put("JetlinkWifiHost", f"{dial[0]}:{dial[1]}")
      jetlink_adapter.apply_wifi_dial()

    InputDialogSP(tr("Jetlink Wi-Fi Address"), "host:port", current_text=f"{host}:{port}", callback=_callback).show()

  @staticmethod
  def _on_prebuilt_toggled(state):
    if state:
      Path(PREBUILT_PATH).touch(exist_ok=True)
    else:
      os.remove(PREBUILT_PATH)
    ui_state.params.put_bool("QuickBootToggle", state)

  def _on_delete_confirm(self, result):
    if result == DialogResult.CONFIRM:
      if os.path.exists(self.error_log_path):
        os.remove(self.error_log_path)

  def _on_error_log_closed(self, result, log_exists):
    if result == DialogResult.CONFIRM and log_exists:
      dialog2 = ConfirmDialog(tr("Would you like to delete this log?"), tr("Yes"), tr("No"), rich=False, callback=self._on_delete_confirm)
      gui_app.push_widget(dialog2)

  def _on_error_log_clicked(self):
    text = ""
    if os.path.exists(self.error_log_path):
      text = f"<b>{datetime.datetime.fromtimestamp(os.path.getmtime(self.error_log_path)).strftime('%d-%b-%Y %H:%M:%S').upper()}</b><br><br>"
      try:
        with open(self.error_log_path) as file:
          text += file.read()
      except Exception:
        pass
    dialog = HtmlModalSP(text=text, callback=lambda result: self._on_error_log_closed(result, os.path.exists(self.error_log_path)))
    gui_app.push_widget(dialog)

  def _update_state(self):
    disable_updates = ui_state.params.get_bool("DisableUpdates")
    show_advanced = ui_state.params.get_bool("ShowAdvancedControls")

    if (prebuilt_file := os.path.exists(PREBUILT_PATH)) != ui_state.params.get_bool("QuickBootToggle"):
      ui_state.params.put_bool("QuickBootToggle", prebuilt_file)
      self.prebuilt_toggle.action_item.set_state(prebuilt_file)

    self.prebuilt_toggle.set_visible(show_advanced and not (self._is_release_branch or self._is_development_branch))
    self.prebuilt_toggle.action_item.set_enabled(disable_updates)

    if disable_updates:
      self.prebuilt_toggle.set_description(tr("When toggled on, this creates a prebuilt file to allow accelerated boot times. When toggled off, it " +
                                              "removes the prebuilt file so compilation of locally edited cpp files can be made."))
    else:
      self.prebuilt_toggle.set_description(tr("Quickboot mode requires updates to be disabled.<br>Enable 'Disable Updates' in the Software panel first."))

    self.enable_copyparty_toggle.set_visible(show_advanced)
    self.enable_github_runner_toggle.set_visible(show_advanced and not self._is_release_branch)
    self.error_log_btn.set_visible(not self._is_release_branch)

    # Jetlink Wi-Fi (developer)
    wifi_dev = ui_state.params.get_bool("JetlinkWifiDev")
    self.jetlink_wifi_toggle.action_item.set_state(wifi_dev)
    self.jetlink_wifi_host_btn.set_visible(wifi_dev)
    host, port = jetlink_adapter.wifi_dial()
    self.jetlink_wifi_host_btn.action_item.set_value(f"{host}:{port}")
    if ui_state.jetlink_link_mode in jetlink_adapter.PORT_MODES:
      self._adb_toggle.action_item.set_state(False)
