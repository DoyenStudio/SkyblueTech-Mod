# coding=utf-8
import base64
import json
import time
from collections import Counter

from mod.server.extraServerApi import GetPlayerList
from skybluetech_scripts.tooldelta.srv import CF, LEVEL_ID
from skybluetech_scripts.tooldelta.general import ServerUninitCallback
from skybluetech_scripts.tooldelta.events.basic import ServerEvent
from skybluetech_scripts.tooldelta.events.server.world import DelServerPlayerEvent
from skybluetech_scripts.tooldelta.extensions.ui_sync import AddSyncPending
from ...common.define import id_enum
from ...common.utils import blueprint as bp
from ...common.events.machinery.blueprint import BlueprintAction, BlueprintUpdate
from .basic import GUIControl, ItemContainer, OperationListener
from .core import RegisterMachine
from .utils.blueprint import library as blueprint_library
from .utils.blueprint.layout import Layout, read_layout
from .utils.blueprint.inventory import available, refund, finish_destroyed_refund
from .utils.blueprint.tasks import capture, examine, build_batch

selecting = {}
watching = {}
_import_assembler = bp.ChunkAssembler(max_pending=4, ttl=20.0)
blueprint_library.set_watchers_getter(lambda: list(watching.keys()))


class DimensionChangeFinishServerEvent(ServerEvent):
    name = "DimensionChangeFinishServerEvent"

    @classmethod
    def unmarshal(cls, data):
        event = cls()
        event.playerId = data["playerId"]
        event.fromDimensionId = data["fromDimensionId"]
        event.toDimensionId = data["toDimensionId"]
        event.toPos = data["toPos"]
        return event


class ServerChatEvent(ServerEvent):
    name = "ServerChatEvent"

    @classmethod
    def unmarshal(cls, data):
        event = cls()
        event.playerId = data["playerId"]
        event.message = data["message"]
        event.data = data
        return event

    def cancel(self):
        self.data["cancel"] = True


def reopen_container(player, screen, title):
    return CF.CreatePlayer(player).OpenNeteaseContainer(screen, title, True)


def _utf8_meta(raw):
    if not isinstance(raw, dict):
        return None
    size = raw.get("size")
    if not isinstance(size, (list, tuple)) or len(size) != 3:
        size = [1, 1, 1]
    return {
        "name": bp.normalize_name(raw.get("name"), default="未命名蓝图"),
        "source": bp.as_utf8(raw.get("source") or "local"),
        "author": bp.as_utf8(raw.get("author") or ""),
        "size": [int(size[0]), int(size[1]), int(size[2])],
        "blocks": int(raw.get("blocks") or 0),
        "material_types": int(raw.get("material_types") or 0),
        "hash": bp.as_utf8(raw.get("hash") or ""),
        "byte_size": int(raw.get("byte_size") or 0),
    }


@RegisterMachine
class BlueprintTable(OperationListener, ItemContainer, GUIControl):
    block_name = id_enum.Machinery.BLUEPRINT_TABLE
    use_global_tick = True
    is_non_energy_machine = True

    def __init__(self, dim, x, y, z, block_entity_data):
        super(BlueprintTable, self).__init__(dim, x, y, z, block_entity_data)
        self.location = (dim, x, y, z)
        self.work = self.layout = self.saved_counts = self.saved_meta = None
        self.needs = Counter()
        self.conflict = ""
        self.status = ""
        self.reopen_on_error = None
        self.job = json.loads(self.bdata["bp_job"] or "null")
        self.task_owner = None
        self.waiting_ok = set()
        self.planned = None
        self._sent_preview = {}
        self._progress_tick = 0
        if self.job and not self.job.get("returning"):
            self.planned = bytearray(base64.b64decode(self.bdata["bp_plan"] or ""))
            try:
                job_blob = self.load_blob("bp_job_blob")
                if job_blob:
                    snapshot = bp.unpack(job_blob)
                elif self.job.get("code"):
                    snapshot = bp.unshare(self.job["code"])
                else:
                    raise ValueError("missing")
                self.layout = Layout(snapshot, self.xyz, self.job["facing"])
                # A legacy job may have reserved a different item aux for a machine base.
                outstanding = Counter()
                for i in bp.py2_xrange(self.job["index"], len(self.layout.units)):
                    if self.planned[i // 8] & (1 << (i % 8)):
                        _, item, count = self.layout.units[i]
                        outstanding[item] += count
                if outstanding - available(self.job["escrow"]):
                    raise ValueError("reserved materials changed")
                self.job.setdefault("total", len(self.layout.units))
            except ValueError:
                self.job["returning"] = True
                self.status = "蓝图方块已不可用，退还剩余材料"
        self.handler.SubscribeOnTicking(self.tick)
        self.handler.SubscribeOnDestroy(self.destroy)
        self.handler.SubscribeOnUnload(self.unload)

    def facing(self):
        states = CF.CreateBlockState(LEVEL_ID).GetBlockStates(self.xyz, self.dim) or {}
        return bp.DIRECTIONS.index(states.get("minecraft:cardinal_direction", "north"))

    def mode(self):
        return self.bdata["bp_mode"] or "build"

    def save_blob(self, prefix, blob):
        # Keep each individual block-entity string below the NBT string limit.
        encoded = bp.encode_blob(blob)
        chunks = [encoded[i:i + 16000] for i in bp.py2_xrange(0, len(encoded), 16000)]
        count_key = prefix + "_chunks"
        legacy = self.bdata["bp_chunks"] if prefix == "bp_snapshot" else 0
        previous = max(self.bdata[count_key] or 0, legacy or 0, 1)
        self.bdata[prefix] = chunks[0]
        for i in bp.py2_xrange(1, max(len(chunks), previous)):
            self.bdata["%s_%d" % (prefix, i)] = chunks[i] if i < len(chunks) else ""
        self.bdata[count_key] = len(chunks)
        if prefix == "bp_snapshot":
            self.bdata["bp_chunks"] = len(chunks)

    def load_blob(self, prefix):
        first = self.bdata[prefix] or ""
        if not first:
            return b""
        count_key = prefix + "_chunks"
        count = self.bdata[count_key] or (self.bdata["bp_chunks"] if prefix == "bp_snapshot" else 1) or 1
        chunks = [first]
        for i in bp.py2_xrange(1, count):
            chunks.append(self.bdata["%s_%d" % (prefix, i)] or "")
        try:
            return base64.b64decode("".join(chunks))
        except (TypeError, ValueError):
            return b""

    def clear_blob(self, prefix):
        count_key = prefix + "_chunks"
        legacy = self.bdata["bp_chunks"] if prefix == "bp_snapshot" else 0
        count = max(self.bdata[count_key] or 0, legacy or 0, 1)
        self.bdata[prefix] = ""
        for i in bp.py2_xrange(1, count):
            self.bdata["%s_%d" % (prefix, i)] = ""
        self.bdata[count_key] = 0
        if prefix == "bp_snapshot":
            self.bdata["bp_chunks"] = 0

    def build_meta(self):
        raw = self.bdata["bp_build_meta"] or ""
        if not raw:
            return None
        try:
            return _utf8_meta(json.loads(raw))
        except ValueError:
            return None

    def _ensure_saved_cache(self):
        if self.saved_counts is not None and (self.saved_meta is not None or not self.bdata["bp_snapshot"]):
            return
        blob = self.load_blob("bp_snapshot")
        if not blob:
            self.saved_counts = Counter()
            self.saved_meta = None
            return
        try:
            filtered, snapshot, layout = read_layout(blob, self.xyz, self.facing())
            if filtered != blob:
                self.save_blob("bp_snapshot", filtered)
                blob = filtered
            size = snapshot[0]
            self.saved_counts = layout.counts
            self.saved_meta = {
                "size": [int(size[0]), int(size[1]), int(size[2])],
                "blocks": int(sum(len(v) for v in snapshot[3].values())),
                "material_types": len(layout.counts),
                "hash": bp.blob_hash(blob),
                "byte_size": len(blob),
                "suggested_name": "蓝图_" + bp.format_size_label(size),
            }
        except ValueError:
            self.saved_counts = Counter()
            self.saved_meta = None

    def IsValidInput(self, slot, item):
        return False

    def send(self, player, action, value=None):
        BlueprintUpdate(self.location, action, value).send(player)

    def notice(self, player, message):
        if player in GetPlayerList():
            CF.CreateMsg(LEVEL_ID).NotifyOneMessage(player, message)

    def reopen(self, player):
        if player in GetPlayerList() and watching.get(player) is self:
            self.send(player, "selected")
            AddSyncPending(player, self.ui_sync)
            reopen_container(player, "BlueprintTableUI.main", "蓝图工作台")

    def send_preview(self, player):
        if not self.layout or self.job:
            return
        blob = self.load_blob("bp_build")
        if not blob:
            return
        facing = self.facing()
        bhash = bp.blob_hash(blob)
        if self._sent_preview.get(player) == (bhash, facing):
            return
        try:
            b64 = bp.encode_blob(blob)
        except ValueError:
            return
        self._sent_preview[player] = (bhash, facing)
        chunks = bp.split_chunks(b64, bp.NET_CHUNK_SIZE)
        tx_id = "pv_%s_%d" % (bhash[:8], int(time.time() * 1000) & 0xffff)
        total = len(chunks)
        for index, chunk in enumerate(chunks):
            self.send(player, "preview_chunk", {
                "tx_id": tx_id,
                "index": index,
                "total": total,
                "chunk": chunk,
                "meta": {
                    "hash": bhash,
                    "facing": facing,
                    "variants": self.layout.variants,
                } if index == 0 else None,
            })

    def publish(self):
        self._ensure_saved_cache()
        build_info = self.build_meta()
        has_preview = bool(self.mode() == "build" and self.layout and not self.job and build_info)
        job_progress = None
        if self.job and not self.job.get("returning"):
            total = self.job.get("total") or (len(self.layout.units) if self.layout else 0)
            job_progress = [int(self.job.get("index", 0)), int(total)]
        payload = {
            "mode": self.mode(),
            "facing": self.facing(),
            "locked": bool(self.job or self.task_owner),
            "status": self.status,
            "conflict": self.conflict,
            "ready": (not self.work and not self.job and not self.conflict
                      and bool(self.layout and self.needs)),
            "job_progress": job_progress,
            "build": build_info,
            "scan": self.saved_meta,
            "build_rows": [(name, aux, n) for (name, aux), n in sorted(self.needs.items())],
            "scan_rows": [(name, aux, n) for (name, aux), n in sorted(self.saved_counts.items())],
            "has_preview": has_preview,
        }
        for player in tuple(self.ui_sync.GetPlayersInSync()):
            if watching.get(player) is self:
                self.send(player, "state", payload)
                if has_preview:
                    self.send_preview(player)

    def maybe_publish_progress(self):
        if not self.job or self.job.get("returning"):
            return
        self._progress_tick += 1
        if self._progress_tick % 6 != 1:
            return
        total = self.job.get("total") or (len(self.layout.units) if self.layout else 0)
        data = {"done": int(self.job.get("index", 0)), "total": int(total)}
        for player in tuple(self.ui_sync.GetPlayersInSync()):
            if watching.get(player) is self:
                self.send(player, "progress", data)

    def clear_previews(self):
        self._sent_preview.clear()
        for player, machine in list(watching.items()):
            if machine is self:
                self.send(player, "clear")

    def set_build_blueprint(self, player, blob, name, source, author="", snapshot=None):
        blob, snapshot, layout = read_layout(blob, self.xyz, self.facing(), snapshot)
        size = snapshot[0]
        meta = {
            "name": bp.normalize_name(name, default="蓝图_" + bp.format_size_label(size)),
            "source": bp.as_utf8(source),
            "author": bp.as_utf8(author or ""),
        }
        self.save_build_data(blob, snapshot, layout, meta)
        self.bdata["bp_mode"] = "build"
        self.clear_previews()
        self.send(player, "imported", {"name": meta["name"]})
        self.refresh_build(player)

    def save_build_data(self, blob, snapshot, layout, meta):
        self.save_blob("bp_build", blob)
        meta.update({
            "size": list(snapshot[0]),
            "blocks": sum(len(indices) for indices in snapshot[3].values()),
            "material_types": len(layout.counts),
            "hash": bp.blob_hash(blob),
            "byte_size": len(blob),
        })
        self.bdata["bp_build_meta"] = json.dumps(meta, separators=(",", ":"))

    def refresh_build(self, player, start=False):
        self.needs.clear()
        self.layout = None
        self.work = None
        self.conflict = ""
        self.status = ""
        blob = self.load_blob("bp_build")
        if blob:
            try:
                filtered, snapshot, layout = read_layout(blob, self.xyz, self.facing())
                if filtered != blob:
                    self.save_build_data(filtered, snapshot, layout, self.build_meta() or {})
                self.layout = layout
            except ValueError as error:
                self.status = "蓝图数据校验失败"
                detail = str(error)
                if detail:
                    self.status += "：" + detail
            else:
                self.work = examine(self, player, start)
                self.task_owner = player if start else None
                self.status = "正在核对材料与位置…"
        self.publish()

    def clear_build(self):
        self.clear_blob("bp_build")
        self.bdata["bp_build_meta"] = ""
        self.layout = None
        self.needs.clear()
        self.conflict = ""
        self.work = None
        self.status = "已清空当前工作台蓝图"
        self.clear_previews()
        self.publish()

    def export_snapshot(self, player, name):
        self._ensure_saved_cache()
        blob = self.load_blob("bp_snapshot")
        if not blob:
            self.status = "请先选择范围"
            self.publish()
            return
        if not self.saved_meta:
            self.status = "选区数据无效，请重新选择"
            self.publish()
            return
        try:
            b64 = bp.encode_blob(blob)
        except ValueError:
            self.status = "选区体积超限"
            self.publish()
            return
        clean_name = bp.normalize_name(name, default=self.saved_meta["suggested_name"])
        meta = {
            "name": clean_name,
            "size": list(self.saved_meta["size"]),
            "blocks": int(self.saved_meta["blocks"]),
            "material_types": int(self.saved_meta["material_types"]),
            "preview_items": blueprint_library.top_preview_items(self.saved_counts),
            "hash": self.saved_meta["hash"],
            "byte_size": len(blob),
            "author": "",
        }
        chunks = bp.split_chunks(b64, bp.NET_CHUNK_SIZE)
        tx_id = "exp_%s_%d" % (meta["hash"][:8], int(time.time() * 1000) & 0xffff)
        total = len(chunks)
        for index, chunk in enumerate(chunks):
            self.send(player, "snapshot_export_chunk", {
                "tx_id": tx_id,
                "index": index,
                "total": total,
                "chunk": chunk,
                "meta": meta if index == 0 else None,
            })

    def publish_snapshot(self, player, name):
        blob = self.load_blob("bp_snapshot")
        if not blob:
            self.status = "请先选择范围"
            self.publish()
            return
        try:
            entry = blueprint_library.publish_blueprint(player, name, blob)
        except ValueError as error:
            self.status = str(error)
            self.publish()
            return
        self.status = "已上传到本存档公开：" + entry["name"]
        self.publish()
        blueprint_library.send_public_list(player)

    def load_snapshot(self, player, name):
        blob = self.load_blob("bp_snapshot")
        if not blob:
            self.status = "请先选择范围"
            self.publish()
            return
        self._ensure_saved_cache()
        default_name = self.saved_meta["suggested_name"] if self.saved_meta else "选区蓝图"
        try:
            self.set_build_blueprint(player, blob, name or default_name, "scan")
        except ValueError as error:
            self.status = "载入失败：" + str(error)
            self.publish()

    def start_job(self, player, blob, planned, escrow):
        self.save_blob("bp_job_blob", blob)
        self.planned = planned
        self.bdata["bp_plan"] = base64.b64encode(bytes(planned))
        self.job = {
            "facing": self.facing(),
            "player": player,
            "escrow": escrow,
            "index": 0,
            "total": len(self.layout.units),
            "returning": False,
        }
        self._progress_tick = 0
        self.checkpoint()
        self.status = "正在搭建…"
        self.clear_previews()

    def checkpoint(self):
        self.bdata["bp_job"] = json.dumps(self.job, separators=(",", ":"))

    def return_stacks(self, player, escrow):
        refund(escrow, player, self.dim, self.xyz)
        if escrow:
            self.job = {"returning": True, "player": player, "escrow": escrow}
            self.checkpoint()

    def finish_job(self):
        refund(self.job["escrow"], self.job["player"], self.dim, self.xyz)
        if not self.job["escrow"]:
            self.job = self.planned = None
            self.bdata["bp_plan"] = ""
            self.clear_blob("bp_job_blob")
            self.layout = None
            self.needs.clear()
            self.conflict = ""
        self.checkpoint()
        self.publish()

    def stop_job(self, reason):
        self.status = reason
        self.notice(self.job["player"], reason)
        self.job["returning"] = True
        self.checkpoint()
        self.finish_job()

    def tick(self):
        if self.job:
            build_batch(self)
        elif self.work:
            try:
                next(self.work)
                return
            except StopIteration:
                pass
            except ValueError as error:
                self.status = str(error)
                if self.reopen_on_error:
                    self.notice(self.reopen_on_error, self.status)
                    self.reopen(self.reopen_on_error)
            self.work = self.task_owner = self.reopen_on_error = None
            self.publish()

    def destroy(self):
        if self.job:
            job, self.job = self.job, None
            finish_destroyed_refund(job["escrow"], job["player"], self.dim, self.xyz)
            self.notice(job["player"], "工作台已拆除，退还剩余材料")

    def unload(self):
        for player, machine in list(watching.items()):
            if machine is self:
                self.send(player, "leave")
                watching.pop(player, None)
                selecting.pop(player, None)
        self._sent_preview.clear()
        self.work = None

    def operate(self, player, action, value):
        if action == "target":
            if selecting.get(player) is not self or player not in self.waiting_ok:
                return
            self.waiting_ok.discard(player)
            if not isinstance(value, (tuple, list)) or len(value) != 3 or not all(type(v) is int for v in value):
                self.notice(player, "请瞄准方块后输入 OK")
                return
            _, size = bp.bounds(bp.front(self.xyz, self.facing()), value)
            if any(n > cap for n, cap in zip(size, bp.LIMIT)):
                self.notice(player, "选区超出最大尺寸 64×32×64")
                return
            if self.work or self.job:
                self.notice(player, "工作台正忙")
                return
            selecting.pop(player, None)
            self.bdata["bp_mode"] = "save"
            self.reopen_on_error = self.task_owner = player
            self.work = capture(self, player, tuple(value))
            self.send(player, "capturing")
            return

        if not self.ui_sync.PlayerInSync(player):
            return
        if action == "open":
            previous = watching.get(player)
            if previous and previous is not self:
                previous.send(player, "leave")
                previous._sent_preview.pop(player, None)
            selecting.pop(player, None)
            watching[player] = self
            self._sent_preview.pop(player, None)
            if self.mode() == "build" and not self.job and not self.work and self.load_blob("bp_build"):
                self.refresh_build(player)
            else:
                self.publish()
            return
        if watching.get(player) is not self:
            return
        if self.job or self.task_owner:
            self.publish()
            return

        if action == "mode" and value in ("build", "save"):
            for other, machine in list(selecting.items()):
                if machine is self:
                    selecting.pop(other)
                    self.send(other, "leave")
            self.bdata["bp_mode"] = value
            if value == "build":
                if self.load_blob("bp_build") and not self.layout:
                    self.refresh_build(player)
                else:
                    self.publish()
            else:
                self.clear_previews()
                self.publish()
        elif action == "select":
            self.bdata["bp_mode"] = "save"
            selecting[player] = self
            self.send(player, "select", self.facing())
        elif action == "export_snapshot":
            name = value.get("name", "") if isinstance(value, dict) else ""
            self.export_snapshot(player, name)
        elif action == "publish_snapshot":
            name = value.get("name", "") if isinstance(value, dict) else ""
            self.publish_snapshot(player, name)
        elif action == "load_snapshot":
            name = value.get("name", "") if isinstance(value, dict) else ""
            self.load_snapshot(player, name)
        elif action == "import_local" and isinstance(value, dict):
            try:
                b64, meta = _import_assembler.feed(
                    player,
                    value.get("tx_id"),
                    value.get("index"),
                    value.get("total"),
                    value.get("chunk"),
                    value.get("meta"),
                )
            except ValueError:
                self.status = "导入分片校验失败"
                self.publish()
                return
            if b64 is None:
                return
            try:
                blob, snapshot = bp.decode_snapshot(b64)
                info = meta if isinstance(meta, dict) else {}
                self.set_build_blueprint(
                    player,
                    blob,
                    info.get("name", ""),
                    "local",
                    info.get("author", ""),
                    snapshot=snapshot,
                )
            except ValueError as error:
                self.status = "蓝图导入失败：" + str(error)
                self.publish()
        elif action == "import_public" and isinstance(value, dict):
            bp_id = value.get("id")
            if not bp_id:
                return
            try:
                entry, blob, _, snapshot = blueprint_library.get_blob(bp_id)
                self.set_build_blueprint(
                    player,
                    blob,
                    entry["name"],
                    "server",
                    entry["author"],
                    snapshot=snapshot,
                )
            except ValueError as error:
                self.status = "导入失败：" + str(error)
                self.publish()
        elif action == "refresh_build":
            self.refresh_build(player)
        elif action == "clear_build":
            self.clear_build()
        elif action == "confirm" and not self.work:
            meta = self.build_meta()
            expected = bp.as_utf8(value) if value else ""
            if not meta or (expected and expected != meta["hash"]):
                self.status = "当前蓝图已变更，请重新确认"
                self.publish()
                return
            self.refresh_build(player, True)


@BlueprintTable.ForOperation(BlueprintAction)
def on_action(event, machine):
    machine.operate(event.player_id, event.action, event.value)


@ServerChatEvent.Listen()
def on_chat(event):
    machine = selecting.get(event.playerId)
    if machine is None or event.message.lower() != "ok":
        return
    if CF.CreateDimension(event.playerId).GetEntityDimensionId() != machine.dim:
        selecting.pop(event.playerId, None)
        return
    event.cancel()
    machine.waiting_ok.add(event.playerId)
    machine.send(event.playerId, "request_target")


@DelServerPlayerEvent.Listen()
def on_leave(event):
    leave_table(event.id)


@DimensionChangeFinishServerEvent.Listen()
def on_dimension_change(event):
    leave_table(event.playerId)


def leave_table(player):
    selecting.pop(player, None)
    _import_assembler.drop_owner(player)
    machine = watching.pop(player, None)
    if machine:
        machine.waiting_ok.discard(player)
        machine._sent_preview.pop(player, None)


@ServerUninitCallback()
def _on_server_uninit():
    selecting.clear()
    watching.clear()
    _import_assembler.clear()
