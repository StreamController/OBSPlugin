from OBSActionBase import OBSActionBase
from ..mixins import State, MixinBase

from abc import ABC
import os
import threading
from loguru import logger as log

# Import gtk modules
import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, Adw


class FilterBase(OBSActionBase, MixinBase, ABC):
    TARGET_KEY = "scene"
    TARGET_ROW_LABEL_KEY = "actions.switch.scene-row.label"
    FILTER_ROW_LABEL_KEY = "actions.toggle-scene-filter-enabled-row.label"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.current_state = State.UNKNOWN

    def _target_name(self):
        return self.get_settings().get(self.TARGET_KEY)

    def _target_names(self):
        try:
            if self.backend.get_connected():
                return self.backend.get_scene_names() or []
        except Exception:
            log.exception("Error loading target names")
        return []

    def on_ready(self):
        self.current_state = State.UNKNOWN
        # Connect to obs if not connected
        if self.backend is not None:
            if not self.plugin_base.get_connected():
                self.reconnect_obs()

        # Show current filter status
        threading.Thread(target=self.show_current_filter_status, daemon=True, name="show_current_filter_status").start()

    def show_current_filter_status(self):
        if not self.plugin_base.get_connected():
            self.current_state = State.UNKNOWN
            self.hide_error()
            self.show_for_state(State.UNKNOWN)
            return
        if not self.get_settings().get("filter"):
            self.current_state = State.UNKNOWN
            self.show_error()
            return

        status = self.backend.get_source_filter(self._target_name(), self.get_settings().get("filter"))
        if status is None:
            self.current_state = State.UNKNOWN
            self.hide_error()
            self.show_for_state(State.UNKNOWN)
            return
        self.hide_error()
        if status["filterEnabled"]:
            self.show_for_state(State.ENABLED)
        else:
            self.show_for_state(State.DISABLED)

    def show_for_state(self, state: State):
        if state == self.current_state:
            # We still want to update media if the state is State.UNKNOWN when we initialize/disconnect
            pass
        else:
            self.current_state = state

        image = "scene_item_disabled.png"

        if state == State.UNKNOWN:
            self.hide_error()
        else:
            self.hide_error()

        if state == State.DISABLED:
            image = "scene_item_disabled.png"
        elif state == State.ENABLED:
            image = "scene_item_enabled.png"

        self.set_media(media_path=os.path.join(self.plugin_base.PATH, "assets", image), size=0.75)

    def get_config_rows(self) -> list:
        super_rows = super().get_config_rows()

        self.target_model = Gtk.StringList()
        self.target_row = Adw.ComboRow(model=self.target_model, title=self.plugin_base.lm.get(self.TARGET_ROW_LABEL_KEY))

        self.filter_model = Gtk.StringList()
        self.filter_row = Adw.ComboRow(model=self.filter_model, title=self.plugin_base.lm.get(self.FILTER_ROW_LABEL_KEY))

        self.connect_signals()

        self.load_target_model()

        super_rows.append(self.target_row)
        super_rows.append(self.filter_row)
        return super_rows + self.mixin_config_rows()

    def connect_signals(self):
        self.target_row.connect("notify::selected", self.on_target_selected)
        self.filter_row.connect("notify::selected", self.on_filter_selected)

    def disconnect_signals(self):
        try:
            self.target_row.disconnect_by_func(self.on_target_selected)
            self.filter_row.disconnect_by_func(self.on_filter_selected)
        except TypeError:
            pass

    def load_target_model(self):
        self.disconnect_signals()
        while self.target_model.get_n_items() > 0:
            self.target_model.remove(0)
        while self.filter_model.get_n_items() > 0:
            self.filter_model.remove(0)

        self.target_model.append("")
        self.filter_model.append("")

        try:
            for name in self._target_names():
                self.target_model.append(name)
        except Exception:
            log.exception("Error in FilterBase load_target_model")

        self.load_configs()
        self.connect_signals()

    def load_filters_for_target(self, target_name, on_done=None):
        self.disconnect_signals()
        while self.filter_model.get_n_items() > 0:
            self.filter_model.remove(0)

        self.filter_model.append("")

        if not target_name:
            if on_done:
                on_done()
            self.connect_signals()
            return

        try:
            if self.backend.get_connected():
                filters = self.backend.get_source_filters(target_name)
                if filters is not None:
                    for item in filters:
                        self.filter_model.append(item.get("filterName"))
        except Exception:
            log.exception("Error in FilterBase load_filters_for_target")

        if on_done:
            on_done()
        self.connect_signals()

    def load_configs(self):
        self.load_config_values()

    def load_config_values(self):
        self.disconnect_signals()
        settings = self.get_settings()
        configured_target = settings.get(self.TARGET_KEY)
        configured_filter = settings.get("filter")

        target_found = False
        if configured_target:
            for i, target_name in enumerate(self.target_model):
                if target_name.get_string() == configured_target:
                    self.target_row.set_selected(i)

                    def select_filter():
                        self.disconnect_signals()
                        filter_found = False
                        if configured_filter:
                            for j, item_name in enumerate(self.filter_model):
                                if item_name.get_string() == configured_filter:
                                    self.filter_row.set_selected(j)
                                    filter_found = True
                                    break
                        if not filter_found:
                            self.filter_row.set_selected(0)
                        self.connect_signals()

                    self.load_filters_for_target(configured_target, on_done=select_filter)
                    target_found = True
                    break

        if not target_found:
            self.target_row.set_selected(0)
            self.load_filters_for_target("", on_done=lambda: self.filter_row.set_selected(0))

    def on_target_selected(self, *args):
        settings = self.get_settings()
        selected_index = self.target_row.get_selected()
        if selected_index == Gtk.INVALID_LIST_POSITION or selected_index < 0 or selected_index >= self.target_model.get_n_items():
            target_name = ""
        else:
            target_name = self.target_model[selected_index].get_string()

        settings[self.TARGET_KEY] = target_name
        settings["filter"] = ""
        self.set_settings(settings)

        self.disconnect_signals()
        self.load_filters_for_target(target_name, on_done=lambda: self.filter_row.set_selected(0))

    def on_filter_selected(self, *args):
        settings = self.get_settings()
        selected_index_item = self.filter_row.get_selected()
        if selected_index_item == Gtk.INVALID_LIST_POSITION or selected_index_item < 0 or selected_index_item >= self.filter_model.get_n_items():
            settings["filter"] = ""
        else:
            settings["filter"] = self.filter_model[selected_index_item].get_string()
        self.set_settings(settings)

    def on_key_down(self):
        if not self.plugin_base.get_connected():
            self.show_error()
            return

        target_name = self._target_name()
        filter_name = self.get_settings().get("filter")
        if target_name in [None, ""]:
            self.set_media(media_path=os.path.join(self.plugin_base.PATH, "assets", "error.png"))
            return
        if filter_name in [None, ""]:
            self.set_media(media_path=os.path.join(self.plugin_base.PATH, "assets", "error.png"))
            return

        try:
            next_state = bool(self.next_state().value)
        except ValueError:
            # Unknown filter state (e.g. filter was removed/renamed in OBS).
            self.show_error()
            return
        self.backend.set_source_filter_enabled(target_name, filter_name, next_state)
        self.on_tick()

    def on_tick(self):
        self.show_current_filter_status()

    def on_connection_established(self):
        if hasattr(self, "target_model") and hasattr(self, "filter_model"):
            self.load_target_model()
