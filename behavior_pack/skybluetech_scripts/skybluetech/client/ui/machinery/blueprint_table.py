# coding=utf-8
import time
from collections import Counter
from mod.client.extraClientApi import GetLocalPlayerId, GetMinecraftEnum, PopTopUI as close_screen
from skybluetech_scripts.tooldelta.cli import CF, LEVEL_ID
from skybluetech_scripts.tooldelta.define import Item
from skybluetech_scripts.tooldelta.ui import Binder, RegistToolDeltaScreen, SCREEN_BASE_PATH, ToolDeltaScreen
from ....common.utils import blueprint as bp
from ....common.events.machinery.blueprint import (
    BlueprintAction,
    BlueprintLibraryReq,
    BlueprintLibraryResp,
)
from ...machinery import blueprint_storage
from ...machinery.blueprint_preview import preview
from .define import BG_PATH, MAIN_PATH, MachinePanelUIProxy
from .utils import SetHoverText, UpdateProgress

TOP_TABS_PATH = SCREEN_BASE_PATH / "root_panel/top_tabs"
FACING_PATH = BG_PATH / "facing_label"
STATUS_PATH = BG_PATH / "status_bar/status"

BUILD_GRID = "bp_build_materials"
SCAN_GRID = "bp_scan_materials"
LIB_GRID = "bp_library_list"

EMPTY_ITEM_ID_AUX = 131072
FACING_LABELS = ("北", "东", "南", "西")
SOURCE_LABELS = {
    "local": "本地蓝图",
    "server": "存档公开",
    "scan": "选区载入",
}

CELL_NORMAL = "textures/ui/cell_image"
CELL_RED = "textures/ui/cell_image_red"
BTN_DEFAULT = "textures/ui/skybluetech/button_default"
BTN_HOVER = "textures/ui/skybluetech/button_hovered"
BTN_PRESSED = "textures/ui/skybluetech/button_pressed"
ICON_UPLOAD = "textures/ui/backup_replace"
ICON_DOWNLOAD = "textures/ui/download_backup"

COLOR_TAB_ACTIVE = (0.16, 0.16, 0.16)
COLOR_TAB_INACTIVE = (0.90, 0.90, 0.90)
COLOR_OK = (0.14, 0.50, 0.18)
COLOR_WARN = (0.72, 0.42, 0.08)
COLOR_ERR = (0.78, 0.16, 0.14)
COLOR_MUTED = (0.36, 0.40, 0.46)
COLOR_DARK = (0.24, 0.24, 0.24)
COLOR_QTY_OK = (1.0, 1.0, 1.0)
COLOR_QTY_SHORT = (1.0, 0.72, 0.72)

TAB_SPECS = (
    ("build", "tab_build", 0, 84, True),
    ("scan", "tab_scan", 84, 84, False),
    ("library", "tab_library", 168, 72, False),
)

_item_info_cache = {}


def _get_item_info(name, aux):
    key = (name, int(aux))
    cached = _item_info_cache.get(key)
    if cached is None:
        info = Item(name, int(aux)).GetBasicInfo()
        id_aux = info.id_aux if info is not None else EMPTY_ITEM_ID_AUX
        hover = CF.CreateItem(LEVEL_ID).GetItemHoverName(name, int(aux)) or name
        hover = bp.as_utf8(hover).replace("§r", "").replace("§f", "")
        cached = (id_aux, hover)
        _item_info_cache[key] = cached
    return cached


def _truncate_text(text, max_chars):
    u = bp.as_text(text)
    if len(u) <= max_chars:
        return bp.as_utf8(u)
    return bp.as_utf8(u[:max_chars - 1]) + "…"


@RegistToolDeltaScreen("BlueprintTableUI.main", is_proxy=True)
class BlueprintTableUI(MachinePanelUIProxy):
    def OnCreate(self):
        preview.clear()
        preview.location = tuple(self.pos)
        preview.panel = self

        self.active_tab = "build"
        self._tab_synced = False
        self.lib_scope = "local"
        self.lib_search = ""
        self.selected_lib_id = None
        self.delete_confirm_id = None
        self.delete_confirm_until = 0.0
        self.renaming_id = None
        self._tx_seq = 0
        self._dl_assembler = bp.ChunkAssembler(max_pending=2, ttl=15.0)

        self.server_mode = None
        self.locked = False
        self.ready = False
        self.conflict = ""
        self.facing = 0
        self.build_info = None
        self.scan_info = None
        self.job_progress = None
        self._last_scan_hash = None
        self._last_suggested_name = ""
        self._scan_name_text = ""
        self._rename_text = ""
        self._local_status_override = ""

        self.build_rows = []
        self.scan_rows = []
        self.stock = Counter()
        self.local_entries = []
        self.server_entries = []
        self.filtered_lib = []
        self.my_player_id = ""
        self.is_op = False
        self.ticks = 0

        self.facing_label = self.GetElement(FACING_PATH).asLabel()
        self.status_label = self.GetElement(STATUS_PATH).asLabel()

        self.page_build = self.ctrl("page_build")
        self.page_scan = self.ctrl("page_scan")
        self.page_library = self.ctrl("page_library")
        self.rename_modal = self.ctrl("rename_modal")

        self.build_grid = self.ctrl("page_build/build_materials").asScrollView().GetContent().asGrid()
        self.scan_grid = self.ctrl("page_scan/scan_materials").asScrollView().GetContent().asGrid()
        self.lib_grid = self.ctrl("page_library/lib_list").asScrollView().GetContent().asGrid()

        self.scan_name_input = self.ctrl("page_scan/scan_name_input").asTextEditBox()
        self.lib_search_input = self.ctrl("page_library/lib_search_input").asTextEditBox()
        self.rename_input = self.ctrl("rename_modal/dialog/rename_input").asTextEditBox()
        self.build_progress_bar = self.ctrl("page_build/build_info_card/progress_bar")

        self.preview_slots = [
            self.ctrl("page_library/lib_detail_card/preview_%d" % i) for i in range(5)
        ]

        self.refresh_stock()
        self.reload_local_entries()
        self.switch_tab("build", notify_server=False)
        self.refresh_scope_buttons()
        self.refresh_build_panel()
        self.refresh_scan_panel()
        self.refresh_library_view()
        self.send("open")
        BlueprintLibraryReq("list").send()

    def ctrl(self, name):
        return self.GetElement(MAIN_PATH / name)

    def tab_ctrl(self, name):
        return self.GetElement(TOP_TABS_PATH / name)

    def send(self, action, value=None):
        BlueprintAction(self.pos[1], self.pos[2], self.pos[3], action, value).send()

    def next_tx_id(self, prefix):
        self._tx_seq += 1
        return "%s_%d_%d" % (prefix, int(time.time() * 1000) & 0xffff, self._tx_seq)

    def set_status(self, text):
        text = bp.as_utf8(text or "")
        self._local_status_override = text
        self.status_label.SetText(text)

    def switch_tab(self, tab_name, notify_server=True):
        if tab_name not in ("build", "scan", "library"):
            return
        self.active_tab = tab_name
        self.reset_delete_confirm()
        self.close_rename_modal()

        self.page_build.SetVisible(tab_name == "build")
        self.page_scan.SetVisible(tab_name == "scan")
        self.page_library.SetVisible(tab_name == "library")

        for key, ctrl_name, x, width, is_leftmost in TAB_SPECS:
            btn = self.tab_ctrl(ctrl_name)
            active = key == tab_name
            suffix = "LeftMost" if is_leftmost else ""
            front = "textures/ui/TabTopFront" + suffix
            back = "textures/ui/TabTopBack" + suffix
            back_hover = "textures/ui/TabTopBack" + suffix + "Hover"
            height = 24 if active else 22
            btn.SetLayer(4 if active else 1)
            btn.SetPos((x, 0 if active else 2))
            btn.SetSize((width, height), True)
            for state_name in ("default", "hover", "pressed"):
                btn[state_name].SetSize((width, height))
            if active:
                btn["default"].asImage().SetSprite(front)
                btn["hover"].asImage().SetSprite(front)
                btn["pressed"].asImage().SetSprite(front)
                btn["label"].asLabel().SetColor(COLOR_TAB_ACTIVE)
            else:
                btn["default"].asImage().SetSprite(back)
                btn["hover"].asImage().SetSprite(back_hover)
                btn["pressed"].asImage().SetSprite(front)
                btn["label"].asLabel().SetColor(COLOR_TAB_INACTIVE)

        if tab_name == "library":
            self.reload_local_entries()
            self.refresh_library_view()
            BlueprintLibraryReq("list").send()
        elif notify_server:
            target_mode = "save" if tab_name == "scan" else "build"
            if self.server_mode != target_mode and not self.locked:
                self.send("mode", target_mode)

    def refresh_stock(self):
        stock = Counter()
        stacks = CF.CreateItem(GetLocalPlayerId()).GetPlayerAllItems(
            GetMinecraftEnum().ItemPosType.INVENTORY, False
        )
        for stack in stacks or ():
            if stack:
                stock[bp.material_key(stack["newItemName"], stack.get("newAuxValue", 0))] += stack["count"]
        self.stock = stock

    def reload_local_entries(self):
        self.local_entries = blueprint_storage.list_local()
        self.refresh_scope_labels()

    def refresh_scope_labels(self):
        self.ctrl("page_library/btn_scope_local/label").asLabel().SetText(
            "本地 (%d)" % len(self.local_entries)
        )
        self.ctrl("page_library/btn_scope_server/label").asLabel().SetText(
            "存档公开 (%d)" % len(self.server_entries)
        )

    def refresh_scope_buttons(self):
        for scope, name in (("local", "btn_scope_local"), ("server", "btn_scope_server")):
            btn = self.ctrl("page_library/" + name)
            selected = scope == self.lib_scope
            btn["default"].asImage().SetSprite(BTN_PRESSED if selected else BTN_DEFAULT)
            btn["hover"].asImage().SetSprite(BTN_PRESSED if selected else BTN_HOVER)

    def _build_material_rows(self, raw_rows):
        rows = []
        for name, aux, count in raw_rows or ():
            id_aux, display_name = _get_item_info(name, aux)
            rows.append((bp.as_utf8(name), int(aux), int(count), id_aux, display_name))
        return rows

    def apply_state(self, state):
        self.server_mode = state.get("mode", "build")
        self.facing = int(state.get("facing", 0)) % 4
        self.locked = bool(state.get("locked"))
        self.ready = bool(state.get("ready"))
        self.conflict = bp.as_utf8(state.get("conflict") or "")
        self.build_info = state.get("build")
        self.scan_info = state.get("scan")
        self.job_progress = state.get("job_progress")

        self.build_rows = self._build_material_rows(state.get("build_rows"))
        self.scan_rows = self._build_material_rows(state.get("scan_rows"))

        self.facing_label.SetText("朝向：" + FACING_LABELS[self.facing])
        server_status = bp.as_utf8(state.get("status") or "")
        if server_status:
            self._local_status_override = ""
            self.status_label.SetText(server_status)
        elif not self._local_status_override:
            if self.build_info and not self.job_progress and self.ready:
                self.status_label.SetText("预览已投射在工作台前方，确认材料齐备后即可开工")
            else:
                self.status_label.SetText("")

        if self.scan_info:
            scan_hash = self.scan_info.get("hash")
            suggested = bp.as_utf8(self.scan_info.get("suggested_name") or "")
            if scan_hash and scan_hash != self._last_scan_hash:
                current_name = bp.as_utf8(self.scan_name_input.GetText() or self._scan_name_text or "").strip()
                if not current_name or current_name == self._last_suggested_name:
                    self.scan_name_input.SetText(suggested)
                    self._scan_name_text = suggested
                self._last_scan_hash = scan_hash
                self._last_suggested_name = suggested

        if not self._tab_synced:
            self._tab_synced = True
            initial = "scan" if (self.server_mode == "save" and not self.job_progress) else "build"
            self.switch_tab(initial, notify_server=False)

        self.refresh_stock()
        self.refresh_build_panel()
        self.refresh_scan_panel()
        return True

    def apply_progress(self, done, total):
        self.job_progress = [int(done), int(total)]
        self.locked = True
        self.refresh_build_panel()
        if total > 0:
            pct = int(min(100, (100 * done) // total))
            self.status_label.SetText("正在搭建：%d / %d（%d%%）" % (done, total, pct))

    def on_imported(self, name):
        self._tab_synced = True
        self.switch_tab("build", notify_server=False)
        if name:
            self.set_status("§a已导入到工作台：" + bp.as_utf8(name))

    def on_snapshot_exported(self, b64, meta):
        try:
            info = meta if isinstance(meta, dict) else {}
            saved = blueprint_storage.save_local(info.get("name", ""), b64, info)
        except ValueError as error:
            self.set_status("§c保存到本地失败：" + str(error))
            return
        self.reload_local_entries()
        if self.active_tab == "library" and self.lib_scope == "local":
            self.refresh_library_view()
        self.set_status("§a已保存到本地 ClientConfig：" + saved["name"])

    def refresh_build_panel(self):
        name_lbl = self.ctrl("page_build/build_header/name").asLabel()
        meta_lbl = self.ctrl("page_build/build_header/meta").asLabel()
        source_lbl = self.ctrl("page_build/build_info_card/source").asLabel()
        ready_lbl = self.ctrl("page_build/build_info_card/readiness").asLabel()
        detail_lbl = self.ctrl("page_build/build_info_card/detail").asLabel()
        pct_lbl = self.ctrl("page_build/build_info_card/progress_label").asLabel()

        self.build_grid.SetGridDimension((5, max(1, (len(self.build_rows) + 4) // 5)))
        self.build_grid.SetPropertyBag({"#maximum_grid_items": len(self.build_rows)})

        has_build = bool(self.build_info)
        self.ctrl("page_build/build_empty").SetVisible(not has_build and not self.job_progress)

        if has_build:
            name_lbl.SetText(_truncate_text(self.build_info.get("name", "未命名蓝图"), 13))
            meta_lbl.SetText("%s · %d格" % (
                bp.format_size_label(self.build_info.get("size")),
                int(self.build_info.get("blocks") or 0),
            ))
            src = SOURCE_LABELS.get(self.build_info.get("source"), "本地蓝图")
            author = bp.as_utf8(self.build_info.get("author") or "")
            if author and self.build_info.get("source") == "server":
                source_lbl.SetText(_truncate_text("来源：" + author, 13))
            else:
                source_lbl.SetText("来源：" + src)
        else:
            name_lbl.SetText("未导入蓝图")
            meta_lbl.SetText("")
            source_lbl.SetText("来源：—")

        total_types = len(self.build_rows)
        ok_types = 0
        for name, aux, count, _, _ in self.build_rows:
            if self.stock[(name, aux)] >= count:
                ok_types += 1
        all_stocked = total_types > 0 and ok_types == total_types

        if self.job_progress:
            done, total = self.job_progress
            ratio = float(done) / max(1, total)
            ready_lbl.SetText("施工：%d / %d" % (done, total))
            ready_lbl.SetColor(COLOR_DARK)
            detail_lbl.SetText("状态：正在搭建")
            detail_lbl.SetColor(COLOR_OK)
            pct_lbl.SetText("%d%%" % int(min(100, ratio * 100)))
            UpdateProgress(self.build_progress_bar, ratio)
            SetHoverText(self.build_progress_bar, "施工进度：%d / %d 单元" % (done, total))
        elif not has_build:
            ready_lbl.SetText("材料：—")
            ready_lbl.SetColor(COLOR_MUTED)
            detail_lbl.SetText("状态：待机")
            detail_lbl.SetColor(COLOR_MUTED)
            pct_lbl.SetText("0%")
            UpdateProgress(self.build_progress_bar, 0.0)
            SetHoverText(self.build_progress_bar, "尚未导入蓝图")
        elif self.conflict:
            ready_lbl.SetText("材料：%d / %d 齐备" % (ok_types, total_types))
            ready_lbl.SetColor(COLOR_WARN)
            detail_lbl.SetText("冲突：" + self.conflict)
            detail_lbl.SetColor(COLOR_ERR)
            ratio = float(ok_types) / max(1, total_types)
            pct_lbl.SetText("%d%%" % int(ratio * 100))
            UpdateProgress(self.build_progress_bar, ratio)
            SetHoverText(self.build_progress_bar, "§c目标位置存在方块冲突：" + self.conflict)
        elif total_types == 0:
            ready_lbl.SetText("材料：已全部建成")
            ready_lbl.SetColor(COLOR_OK)
            detail_lbl.SetText("状态：无需补充")
            detail_lbl.SetColor(COLOR_OK)
            pct_lbl.SetText("100%")
            UpdateProgress(self.build_progress_bar, 1.0)
            SetHoverText(self.build_progress_bar, "§a所有蓝图方块已就位")
        else:
            ratio = float(ok_types) / total_types
            ready_lbl.SetText("材料：%d / %d 齐备" % (ok_types, total_types))
            ready_lbl.SetColor(COLOR_OK if all_stocked else COLOR_ERR)
            if all_stocked and self.ready:
                detail_lbl.SetText("状态：材料齐备")
                detail_lbl.SetColor(COLOR_OK)
            else:
                detail_lbl.SetText("状态：缺 %d 种材料" % (total_types - ok_types))
                detail_lbl.SetColor(COLOR_ERR)
            pct_lbl.SetText("%d%%" % int(ratio * 100))
            UpdateProgress(self.build_progress_bar, ratio)
            SetHoverText(
                self.build_progress_bar,
                "背包材料齐备度：%d / %d 种" % (ok_types, total_types),
            )

        can_start = bool(self.ready and not self.locked and all_stocked)
        can_manage = bool(has_build and not self.locked)
        self.ctrl("page_build/btn_open_library").SetAlpha(0.45 if self.locked else 1.0)
        self.ctrl("page_build/btn_refresh_build").SetAlpha(1.0 if can_manage else 0.45)
        self.ctrl("page_build/btn_clear_build").SetAlpha(1.0 if can_manage else 0.45)
        start_btn = self.ctrl("page_build/btn_start_build")
        start_btn.SetAlpha(1.0 if can_start else 0.45)
        start_btn["label"].asLabel().SetText("正在施工…" if self.job_progress else "开始搭建")

    def refresh_scan_panel(self):
        meta_lbl = self.ctrl("page_scan/scan_header/meta").asLabel()
        line1 = self.ctrl("page_scan/scan_summary_card/line1").asLabel()
        line2 = self.ctrl("page_scan/scan_summary_card/line2").asLabel()

        self.scan_grid.SetGridDimension((5, max(1, (len(self.scan_rows) + 4) // 5)))
        self.scan_grid.SetPropertyBag({"#maximum_grid_items": len(self.scan_rows)})

        has_scan = bool(self.scan_info and self.scan_rows)
        self.ctrl("page_scan/scan_empty").SetVisible(not has_scan)

        if has_scan:
            meta_lbl.SetText("%s · %d格" % (
                bp.format_size_label(self.scan_info.get("size")),
                int(self.scan_info.get("blocks") or 0),
            ))
            line1.SetText("共 %d 种材料" % int(self.scan_info.get("material_types") or len(self.scan_rows)))
            line2.SetText("体积：" + bp.format_bytes(self.scan_info.get("byte_size")))
        else:
            meta_lbl.SetText("")
            line1.SetText("未采集")
            line2.SetText("上限 64×32×64")

        can_save = bool(has_scan and not self.locked)
        self.ctrl("page_scan/btn_select_area").SetAlpha(0.45 if self.locked else 1.0)
        self.ctrl("page_scan/btn_save_local").SetAlpha(1.0 if can_save else 0.45)
        self.ctrl("page_scan/btn_upload_public").SetAlpha(1.0 if can_save else 0.45)
        self.ctrl("page_scan/btn_load_snapshot").SetAlpha(1.0 if can_save else 0.45)

    def _current_lib_pool(self):
        return self.local_entries if self.lib_scope == "local" else self.server_entries

    def _selected_lib_entry(self):
        if not self.selected_lib_id:
            return None
        for entry in self.filtered_lib:
            if entry["id"] == self.selected_lib_id:
                return entry
        return None

    def refresh_library_view(self):
        self.refresh_scope_labels()
        self.refresh_scope_buttons()
        query = bp.as_text(self.lib_search).strip().lower()
        pool = self._current_lib_pool()
        if query:
            filtered = []
            for entry in pool:
                name_u = bp.as_text(entry.get("name", "")).lower()
                author_u = bp.as_text(entry.get("author", "")).lower()
                if query in name_u or query in author_u:
                    filtered.append(entry)
            self.filtered_lib = filtered
        else:
            self.filtered_lib = list(pool)

        ids = [entry["id"] for entry in self.filtered_lib]
        if self.selected_lib_id not in ids:
            self.selected_lib_id = ids[0] if ids else None
            self.reset_delete_confirm()

        self.lib_grid.SetGridDimension((1, max(1, len(self.filtered_lib))))
        self.lib_grid.SetPropertyBag({"#maximum_grid_items": len(self.filtered_lib)})

        empty_panel = self.ctrl("page_library/lib_empty")
        empty_panel.SetVisible(not self.filtered_lib)
        if not self.filtered_lib:
            empty_text = "未找到匹配蓝图" if query else (
                "本地暂无蓝图" if self.lib_scope == "local" else "本存档暂无公开蓝图"
            )
            empty_panel["label"].asLabel().SetText(empty_text)

        self.refresh_library_inspector()

    def refresh_library_inspector(self):
        entry = self._selected_lib_entry()
        name_lbl = self.ctrl("page_library/lib_detail_card/name").asLabel()
        meta1 = self.ctrl("page_library/lib_detail_card/meta1").asLabel()
        meta2 = self.ctrl("page_library/lib_detail_card/meta2").asLabel()

        preview_items = []
        if entry is not None:
            name_lbl.SetText(_truncate_text(entry.get("name", ""), 12))
            meta1.SetText("%s · %d格" % (
                bp.format_size_label(entry.get("size")),
                int(entry.get("blocks") or 0),
            ))
            author = bp.as_utf8(entry.get("author") or "")
            if self.lib_scope == "server":
                meta2.SetText(_truncate_text("作者：" + (author or "未知"), 14))
            elif author:
                meta2.SetText(_truncate_text("来自：" + author + " · " + bp.format_bytes(entry.get("byte_size")), 15))
            else:
                meta2.SetText("%d种材料 · %s" % (
                    int(entry.get("material_types") or 0),
                    bp.format_bytes(entry.get("byte_size")),
                ))
            preview_items = entry.get("preview_items") or []
        else:
            name_lbl.SetText("未选择蓝图")
            meta1.SetText("")
            meta2.SetText("")

        for i, slot in enumerate(self.preview_slots):
            renderer = slot["item"].asItemRenderer()
            if i < len(preview_items):
                item_name, item_aux = preview_items[i][0], int(preview_items[i][1])
                item_obj = Item(item_name, item_aux)
                if item_obj.GetBasicInfo() is not None:
                    renderer.SetVisible(True)
                    renderer.SetUiItem(item_obj)
                else:
                    renderer.SetVisible(False)
            else:
                renderer.SetVisible(False)

        has_sel = entry is not None
        is_local = self.lib_scope == "local"
        btn_import = self.ctrl("page_library/btn_lib_import")
        btn_transfer = self.ctrl("page_library/btn_lib_transfer")
        btn_rename = self.ctrl("page_library/btn_lib_rename")
        btn_delete = self.ctrl("page_library/btn_lib_delete")

        btn_import.SetAlpha(1.0 if (has_sel and not self.locked) else 0.45)
        btn_transfer.SetAlpha(1.0 if has_sel else 0.45)
        if is_local:
            btn_transfer["icon"].asImage().SetSprite(ICON_UPLOAD)
            btn_transfer["label"].asLabel().SetText("上传存档公开")
            btn_rename.SetVisible(True)
            btn_rename.SetAlpha(1.0 if has_sel else 0.45)
            btn_delete.SetVisible(True)
            btn_delete.SetPos((247, 134))
            btn_delete.SetSize((55, 18), True)
            for state_name in ("default", "hover", "pressed"):
                btn_delete[state_name].SetSize((55, 18))
            btn_delete.SetAlpha(1.0 if has_sel else 0.45)
            confirming = has_sel and self.delete_confirm_id == entry["id"]
            btn_delete["label"].asLabel().SetText("确认?" if confirming else "删除")
        else:
            btn_transfer["icon"].asImage().SetSprite(ICON_DOWNLOAD)
            already_local = has_sel and blueprint_storage.has_hash(entry.get("hash"))
            btn_transfer["label"].asLabel().SetText("再次下载到本地" if already_local else "下载到本地")
            btn_rename.SetVisible(False)
            can_delete_pub = has_sel and (
                entry.get("author_id") == self.my_player_id or self.is_op
            )
            btn_delete.SetVisible(can_delete_pub)
            if can_delete_pub:
                btn_delete.SetPos((190, 134))
                btn_delete.SetSize((112, 18), True)
                for state_name in ("default", "hover", "pressed"):
                    btn_delete[state_name].SetSize((112, 18))
                btn_delete.SetAlpha(1.0)
                confirming = self.delete_confirm_id == entry["id"]
                btn_delete["label"].asLabel().SetText("再次点击确认删除" if confirming else "删除公开蓝图")

    def reset_delete_confirm(self):
        self.delete_confirm_id = None
        self.delete_confirm_until = 0.0

    def open_rename_modal(self, entry):
        self.renaming_id = entry["id"]
        self._rename_text = entry["name"]
        self.rename_input.SetText(entry["name"])
        self.rename_modal.SetVisible(True)

    def close_rename_modal(self):
        self.renaming_id = None
        self._rename_text = ""
        self.rename_modal.SetVisible(False)

    def OnTicking(self):
        self.ticks += 1
        if self.server_mode is None and self.ticks % 12 == 1:
            self.send("open")
        if self.active_tab == "build" and self.ticks % 12 == 0:
            self.refresh_stock()
            self.refresh_build_panel()
        if self.active_tab == "library":
            if self.ticks % 6 == 0:
                current = self.lib_search_input.GetText()
                if current is not None:
                    cur_utf8 = bp.as_utf8(current)
                    if cur_utf8 != self.lib_search:
                        self.lib_search = cur_utf8
                        self.refresh_library_view()
            if self.delete_confirm_id and time.time() > self.delete_confirm_until:
                self.reset_delete_confirm()
                self.refresh_library_inspector()

    def close_for_selection(self):
        close_screen()

    def _send_chunked_local_import(self, entry, b64_blob):
        chunks = bp.split_chunks(b64_blob, bp.NET_CHUNK_SIZE)
        tx_id = self.next_tx_id("imp")
        total = len(chunks)
        meta = {"name": entry["name"], "author": entry.get("author", "")}
        for index, chunk in enumerate(chunks):
            self.send("import_local", {
                "tx_id": tx_id,
                "index": index,
                "total": total,
                "chunk": chunk,
                "meta": meta if index == 0 else None,
            })

    def _send_chunked_public_upload(self, name, b64_blob):
        chunks = bp.split_chunks(b64_blob, bp.NET_CHUNK_SIZE)
        tx_id = self.next_tx_id("up")
        total = len(chunks)
        meta = {"name": name}
        for index, chunk in enumerate(chunks):
            BlueprintLibraryReq("upload", {
                "tx_id": tx_id,
                "index": index,
                "total": total,
                "chunk": chunk,
                "meta": meta if index == 0 else None,
            }).send()

    # ---- Server Library Response Listener ----

    @ToolDeltaScreen.Listen(BlueprintLibraryResp)
    def on_library_resp(self, event):
        action = event.action
        payload = event.payload if isinstance(event.payload, dict) else {}
        if action in ("list", "upload_ok", "delete_ok"):
            self.server_entries = payload.get("items") or []
            if "player_id" in payload:
                self.my_player_id = bp.as_utf8(payload.get("player_id") or "")
            if "is_op" in payload:
                self.is_op = bool(payload.get("is_op"))
            self.refresh_scope_labels()
            if self.active_tab == "library":
                self.refresh_library_view()
            if action == "upload_ok":
                entry = payload.get("entry") or {}
                self.set_status("§a已上传到本存档公开：" + bp.as_utf8(entry.get("name", "")))
            elif action == "delete_ok":
                self.reset_delete_confirm()
                self.set_status("已删除公开蓝图：" + bp.as_utf8(payload.get("deleted_name", "")))
        elif action == "dirty":
            BlueprintLibraryReq("list").send()
        elif action == "download_chunk":
            try:
                b64, entry = self._dl_assembler.feed(
                    "download",
                    payload.get("tx_id"),
                    payload.get("index"),
                    payload.get("total"),
                    payload.get("chunk"),
                    payload.get("entry"),
                )
            except ValueError:
                self.set_status("§c下载分片校验失败")
                return
            if b64 is None:
                return
            try:
                info = entry if isinstance(entry, dict) else {}
                saved = blueprint_storage.save_local(info.get("name", ""), b64, info)
            except ValueError as error:
                self.set_status("§c下载保存失败：" + str(error))
                return
            self.reload_local_entries()
            if self.active_tab == "library":
                self.refresh_library_view()
            self.set_status("§a已下载到本地：" + saved["name"])
        elif action == "error":
            self.set_status("§c" + bp.as_utf8(payload.get("message", "操作失败")))

    # ---- Tab Switching Bindings ----

    @Binder.binding(Binder.BF_ButtonClickUp, "#Blueprint.tab_build")
    def on_tab_build(self, _):
        self._tab_synced = True
        self.switch_tab("build")

    @Binder.binding(Binder.BF_ButtonClickUp, "#Blueprint.tab_scan")
    def on_tab_scan(self, _):
        self._tab_synced = True
        self.switch_tab("scan")

    @Binder.binding(Binder.BF_ButtonClickUp, "#Blueprint.tab_library")
    def on_tab_library(self, _):
        self._tab_synced = True
        self.switch_tab("library")

    # ---- Page Build Bindings ----

    @Binder.binding(Binder.BF_ButtonClickUp, "#Blueprint.open_library")
    def on_open_library(self, _):
        if self.locked:
            return
        self._tab_synced = True
        self.switch_tab("library")

    @Binder.binding(Binder.BF_ButtonClickUp, "#Blueprint.refresh_build")
    def on_refresh_build(self, _):
        if self.locked or not self.build_info:
            return
        self.refresh_stock()
        self.send("refresh_build")

    @Binder.binding(Binder.BF_ButtonClickUp, "#Blueprint.clear_build")
    def on_clear_build(self, _):
        if self.locked or not self.build_info:
            return
        self.send("clear_build")

    @Binder.binding(Binder.BF_ButtonClickUp, "#Blueprint.confirm")
    def on_confirm(self, _):
        if self.locked or not self.ready or not self.build_info:
            return
        self.refresh_stock()
        for name, aux, count, _, _ in self.build_rows:
            if self.stock[(name, aux)] < count:
                self.set_status("§c背包材料不足")
                self.refresh_build_panel()
                return
        self.send("confirm", self.build_info.get("hash", ""))

    # ---- Page Scan Bindings ----

    @Binder.binding(Binder.BF_ButtonClickUp, "#Blueprint.select")
    def on_select_area(self, _):
        if self.locked:
            return
        self.send("select")

    def _current_scan_name(self):
        raw = self.scan_name_input.GetText()
        if raw is not None:
            return bp.as_utf8(raw)
        return self._scan_name_text

    @Binder.binding(Binder.BF_EditChanged, "#Blueprint.scan_name")
    def on_scan_name_changed(self, args):
        self._scan_name_text = bp.as_utf8(args.get("Text", ""))

    @Binder.binding(Binder.BF_ButtonClickUp, "#Blueprint.save_local")
    def on_save_local(self, _):
        if self.locked or not self.scan_info:
            self.set_status("请先选择采集范围")
            return
        name = self._current_scan_name()
        self.set_status("正在保存到本地…")
        self.send("export_snapshot", {"name": name})

    @Binder.binding(Binder.BF_ButtonClickUp, "#Blueprint.upload_snapshot")
    def on_upload_snapshot(self, _):
        if self.locked or not self.scan_info:
            self.set_status("请先选择采集范围")
            return
        name = self._current_scan_name()
        self.set_status("正在上传到本存档公开…")
        self.send("publish_snapshot", {"name": name})

    @Binder.binding(Binder.BF_ButtonClickUp, "#Blueprint.load_snapshot")
    def on_load_snapshot(self, _):
        if self.locked or not self.scan_info:
            self.set_status("请先选择采集范围")
            return
        name = self._current_scan_name()
        self.send("load_snapshot", {"name": name})

    # ---- Page Library Bindings ----

    @Binder.binding(Binder.BF_ButtonClickUp, "#Blueprint.scope_local")
    def on_scope_local(self, _):
        if self.lib_scope != "local":
            self.lib_scope = "local"
            self.selected_lib_id = None
            self.reset_delete_confirm()
            self.reload_local_entries()
            self.refresh_library_view()

    @Binder.binding(Binder.BF_ButtonClickUp, "#Blueprint.scope_server")
    def on_scope_server(self, _):
        if self.lib_scope != "server":
            self.lib_scope = "server"
            self.selected_lib_id = None
            self.reset_delete_confirm()
            self.refresh_library_view()
            BlueprintLibraryReq("list").send()

    @Binder.binding(Binder.BF_EditChanged, "#Blueprint.lib_search")
    def on_lib_search_changed(self, args):
        self.lib_search = bp.as_utf8(args.get("Text", ""))
        self.refresh_library_view()

    @Binder.binding(Binder.BF_ButtonClickUp, "#Blueprint.lib_refresh")
    def on_lib_refresh(self, _):
        self.reload_local_entries()
        BlueprintLibraryReq("list").send()
        self.refresh_library_view()
        self.set_status("已刷新蓝图列表")

    @Binder.binding(Binder.BF_ButtonClickUp, "#Blueprint.lib_select")
    def on_lib_select(self, params):
        index = params.get("#collection_index", -1)
        if not 0 <= index < len(self.filtered_lib):
            return
        target_id = self.filtered_lib[index]["id"]
        if target_id != self.selected_lib_id:
            self.selected_lib_id = target_id
            self.reset_delete_confirm()
            self.refresh_library_inspector()

    @Binder.binding(Binder.BF_ButtonClickUp, "#Blueprint.lib_import")
    def on_lib_import(self, _):
        if self.locked:
            self.set_status("§c工作台正在施工或处理中")
            return
        entry = self._selected_lib_entry()
        if entry is None:
            return
        if self.lib_scope == "local":
            b64 = blueprint_storage.get_local_blob(entry["id"])
            if not b64:
                self.set_status("§c本地蓝图数据缺失")
                return
            self.set_status("正在导入蓝图…")
            self._send_chunked_local_import(entry, b64)
        else:
            self.set_status("正在从存档导入蓝图…")
            self.send("import_public", {"id": entry["id"]})

    @Binder.binding(Binder.BF_ButtonClickUp, "#Blueprint.lib_transfer")
    def on_lib_transfer(self, _):
        entry = self._selected_lib_entry()
        if entry is None:
            return
        if self.lib_scope == "local":
            b64 = blueprint_storage.get_local_blob(entry["id"])
            if not b64:
                self.set_status("§c本地蓝图数据缺失")
                return
            self.set_status("正在上传到本存档公开…")
            self._send_chunked_public_upload(entry["name"], b64)
        else:
            self.set_status("正在下载到本地…")
            BlueprintLibraryReq("download", {"id": entry["id"]}).send()

    @Binder.binding(Binder.BF_ButtonClickUp, "#Blueprint.lib_rename")
    def on_lib_rename(self, _):
        if self.lib_scope != "local":
            return
        entry = self._selected_lib_entry()
        if entry is not None:
            self.open_rename_modal(entry)

    @Binder.binding(Binder.BF_ButtonClickUp, "#Blueprint.lib_delete")
    def on_lib_delete(self, _):
        entry = self._selected_lib_entry()
        if entry is None:
            return
        if self.lib_scope == "server":
            if entry.get("author_id") != self.my_player_id and not self.is_op:
                self.set_status("§c仅上传者或管理员可删除")
                return
        now = time.time()
        if self.delete_confirm_id != entry["id"] or now > self.delete_confirm_until:
            self.delete_confirm_id = entry["id"]
            self.delete_confirm_until = now + 4.0
            self.refresh_library_inspector()
            return
        self.reset_delete_confirm()
        if self.lib_scope == "local":
            try:
                removed = blueprint_storage.delete_local(entry["id"])
            except ValueError as error:
                self.set_status("§c" + str(error))
                return
            self.reload_local_entries()
            self.refresh_library_view()
            self.set_status("已删除本地蓝图：" + removed["name"])
        else:
            BlueprintLibraryReq("delete", {"id": entry["id"]}).send()

    # ---- Rename Modal Bindings ----

    @Binder.binding(Binder.BF_EditChanged, "#Blueprint.rename_edit")
    def on_rename_edit_changed(self, args):
        self._rename_text = bp.as_utf8(args.get("Text", ""))

    @Binder.binding(Binder.BF_ButtonClickUp, "#Blueprint.rename_cancel")
    def on_rename_cancel(self, _):
        self.close_rename_modal()

    @Binder.binding(Binder.BF_ButtonClickUp, "#Blueprint.rename_ok")
    def on_rename_ok(self, _):
        if not self.renaming_id:
            self.close_rename_modal()
            return
        raw = self.rename_input.GetText()
        new_name = bp.as_utf8(raw) if raw is not None else self._rename_text
        try:
            updated = blueprint_storage.rename_local(self.renaming_id, new_name)
        except ValueError as error:
            self.set_status("§c" + str(error))
            self.close_rename_modal()
            return
        self.close_rename_modal()
        self.reload_local_entries()
        self.refresh_library_view()
        self.set_status("已重命名为：" + updated["name"])

    # ---- Build Materials Collection Bindings ----

    @Binder.binding_collection(Binder.BF_BindInt, BUILD_GRID, "#Blueprint.build_mat_count")
    def build_mat_count(self, _):
        return len(getattr(self, "build_rows", ()))

    @Binder.binding_collection(Binder.BF_BindString, BUILD_GRID, "#Blueprint.build_mat_bg")
    def build_mat_bg(self, index):
        if 0 <= index < len(self.build_rows):
            name, aux, count, _, _ = self.build_rows[index]
            if self.stock[(name, aux)] < count:
                return CELL_RED
        return CELL_NORMAL

    @Binder.binding_collection(Binder.BF_BindInt, BUILD_GRID, "#Blueprint.build_mat_item")
    def build_mat_item(self, index):
        if 0 <= index < len(self.build_rows):
            return self.build_rows[index][3]
        return EMPTY_ITEM_ID_AUX

    @Binder.binding_collection(Binder.BF_BindString, BUILD_GRID, "#Blueprint.build_mat_qty")
    def build_mat_qty(self, index):
        if not 0 <= index < len(self.build_rows):
            return ""
        name, aux, count, _, _ = self.build_rows[index]
        return "%d/%d" % (self.stock[(name, aux)], count)

    @Binder.binding_collection(Binder.BF_BindColor, BUILD_GRID, "#Blueprint.build_mat_qty_color")
    def build_mat_qty_color(self, index):
        if 0 <= index < len(self.build_rows):
            name, aux, count, _, _ = self.build_rows[index]
            if self.stock[(name, aux)] < count:
                return COLOR_QTY_SHORT
        return COLOR_QTY_OK

    @Binder.binding_collection(Binder.BF_BindString, BUILD_GRID, "#Blueprint.build_mat_hover")
    def build_mat_hover(self, index):
        if not 0 <= index < len(self.build_rows):
            return ""
        name, aux, count, _, display_name = self.build_rows[index]
        have = self.stock[(name, aux)]
        if have < count:
            return "%s\n§7需要：§f%d\n§7持有：§c%d（缺少 %d）" % (display_name, count, have, count - have)
        return "%s\n§7需要：§f%d\n§7持有：§a%d" % (display_name, count, have)

    # ---- Scan Materials Collection Bindings ----

    @Binder.binding_collection(Binder.BF_BindInt, SCAN_GRID, "#Blueprint.scan_mat_count")
    def scan_mat_count(self, _):
        return len(getattr(self, "scan_rows", ()))

    @Binder.binding_collection(Binder.BF_BindString, SCAN_GRID, "#Blueprint.scan_mat_bg")
    def scan_mat_bg(self, _):
        return CELL_NORMAL

    @Binder.binding_collection(Binder.BF_BindInt, SCAN_GRID, "#Blueprint.scan_mat_item")
    def scan_mat_item(self, index):
        if 0 <= index < len(self.scan_rows):
            return self.scan_rows[index][3]
        return EMPTY_ITEM_ID_AUX

    @Binder.binding_collection(Binder.BF_BindString, SCAN_GRID, "#Blueprint.scan_mat_qty")
    def scan_mat_qty(self, index):
        if not 0 <= index < len(self.scan_rows):
            return ""
        return str(self.scan_rows[index][2])

    @Binder.binding_collection(Binder.BF_BindColor, SCAN_GRID, "#Blueprint.scan_mat_qty_color")
    def scan_mat_qty_color(self, _):
        return COLOR_QTY_OK

    @Binder.binding_collection(Binder.BF_BindString, SCAN_GRID, "#Blueprint.scan_mat_hover")
    def scan_mat_hover(self, index):
        if not 0 <= index < len(self.scan_rows):
            return ""
        _, _, count, _, display_name = self.scan_rows[index]
        return "%s\n§7数量：§f%d" % (display_name, count)

    # ---- Library List Collection Bindings ----

    @Binder.binding_collection(Binder.BF_BindInt, LIB_GRID, "#Blueprint.lib_count")
    def lib_count(self, _):
        return len(getattr(self, "filtered_lib", ()))

    @Binder.binding_collection(Binder.BF_BindString, LIB_GRID, "#Blueprint.lib_card_bg")
    def lib_card_bg(self, index):
        if 0 <= index < len(self.filtered_lib):
            if self.filtered_lib[index]["id"] == self.selected_lib_id:
                return BTN_PRESSED
        return BTN_DEFAULT

    @Binder.binding_collection(Binder.BF_BindBool, LIB_GRID, "#Blueprint.lib_selected")
    def lib_selected(self, index):
        if 0 <= index < len(self.filtered_lib):
            return self.filtered_lib[index]["id"] == self.selected_lib_id
        return False

    @Binder.binding_collection(Binder.BF_BindString, LIB_GRID, "#Blueprint.lib_name")
    def lib_name(self, index):
        if not 0 <= index < len(self.filtered_lib):
            return ""
        return _truncate_text(self.filtered_lib[index].get("name", ""), 13)

    @Binder.binding_collection(Binder.BF_BindString, LIB_GRID, "#Blueprint.lib_size")
    def lib_size(self, index):
        if not 0 <= index < len(self.filtered_lib):
            return ""
        return bp.format_size_label(self.filtered_lib[index].get("size"))

    @Binder.binding_collection(Binder.BF_BindString, LIB_GRID, "#Blueprint.lib_sub")
    def lib_sub(self, index):
        if not 0 <= index < len(self.filtered_lib):
            return ""
        entry = self.filtered_lib[index]
        blocks = int(entry.get("blocks") or 0)
        author = bp.as_utf8(entry.get("author") or "")
        if self.lib_scope == "server":
            return _truncate_text("%s · %d格" % (author or "未知", blocks), 16)
        if author:
            return _truncate_text("来自 %s · %d格" % (author, blocks), 16)
        return "%d格 · %d种材料" % (blocks, int(entry.get("material_types") or 0))

    @Binder.binding_collection(Binder.BF_BindString, LIB_GRID, "#Blueprint.lib_badge")
    def lib_badge(self, index):
        if not 0 <= index < len(self.filtered_lib):
            return ""
        if self.lib_scope == "server":
            if blueprint_storage.has_hash(self.filtered_lib[index].get("hash")):
                return "已下载"
        return ""

    def OnDestroy(self):
        self._dl_assembler.clear()
        if preview.panel is self:
            preview.panel = None
