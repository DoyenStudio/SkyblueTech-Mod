# coding=utf-8
import math

from skybluetech_scripts.tooldelta.define import Item
from skybluetech_scripts.tooldelta.extensions.allitems_getter import GetItemsByTag

from ...define.id_enum.fluids import Fluids
from ..core.define import CategoryType, Element, Input, Output, ToStr

try:
    _INT_TYPES = (int, long)  # noqa: F821
except NameError:
    _INT_TYPES = (int,)

try:
    _STR_TYPES = (str, unicode)  # noqa: F821
except NameError:
    _STR_TYPES = (str,)

MAX_INT32 = 0x7fffffff
MAX_GENERATED_RF_BUDGET = (0x7fffffff << 31) + 0x7fffffff

GLOBAL_FORBIDDEN_INPUT_IDS = set(["minecraft:air"])
GLOBAL_FORBIDDEN_OUTPUT_IDS = set(["minecraft:air"])
_custom_validators = []  # type: list


def AddForbiddenInputIds(ids):
    GLOBAL_FORBIDDEN_INPUT_IDS.update(ToStr(item_id) for item_id in ids)


def RemoveForbiddenInputIds(ids):
    for item_id in ids:
        GLOBAL_FORBIDDEN_INPUT_IDS.discard(ToStr(item_id))


def AddForbiddenOutputIds(ids):
    GLOBAL_FORBIDDEN_OUTPUT_IDS.update(ToStr(item_id) for item_id in ids)


def RemoveForbiddenOutputIds(ids):
    for item_id in ids:
        GLOBAL_FORBIDDEN_OUTPUT_IDS.discard(ToStr(item_id))


def RegisterCustomRecipeValidator(callback):
    """
    注册自定义配方附加校验器：callback(recipe_cls, normalized_data, errors)。
    校验不通过时向 errors(list[str]) 追加错误提示即可。
    """
    if callback not in _custom_validators:
        _custom_validators.append(callback)


def UnregisterCustomRecipeValidator(callback):
    if callback in _custom_validators:
        _custom_validators.remove(callback)


class RecipeValidationError(ValueError):
    def __init__(self, errors):
        # type: (list[str] | str) -> None
        if isinstance(errors, _STR_TYPES):
            self.errors = [ToStr(errors)]
        else:
            self.errors = [ToStr(err) for err in errors]
        ValueError.__init__(self, "; ".join(self.errors))


class SlotRule(object):
    def __init__(
        self,
        required=False,      # type: bool
        editable=True,       # type: bool
        min_count=1,         # type: float | int
        max_count=64,        # type: float | int | None
        integer_only=True,   # type: bool
        catalyst=False,      # type: bool
        allow_tag=True,      # type: bool
        allow_aux=True,      # type: bool
        allow_prob=True,     # type: bool
        allowed_ids=None,    # type: object
        forbidden_ids=None,  # type: object
        default=None,        # type: Element | None
    ):
        self.required = bool(required)
        self.editable = bool(editable)
        self.catalyst = bool(catalyst)
        self.min_count = 0 if self.catalyst else min_count
        self.max_count = 0 if self.catalyst else max_count
        self.integer_only = bool(integer_only)
        self.allow_tag = bool(allow_tag)
        self.allow_aux = bool(allow_aux)
        self.allow_prob = bool(allow_prob)
        self.allowed_ids = allowed_ids
        self.forbidden_ids = (
            frozenset(ToStr(i) for i in forbidden_ids)
            if forbidden_ids is not None
            else None
        )
        self.default = default

    def to_dict(self):
        return {
            "required": self.required,
            "editable": self.editable,
            "min_count": self.min_count,
            "max_count": self.max_count,
            "integer_only": self.integer_only,
            "catalyst": self.catalyst,
            "allow_tag": self.allow_tag,
            "allow_aux": self.allow_aux,
            "allow_prob": self.allow_prob,
            "allowed_ids": (
                sorted(ToStr(i) for i in self.allowed_ids)
                if self.allowed_ids is not None and not callable(self.allowed_ids)
                else None
            ),
            "forbidden_ids": (
                sorted(self.forbidden_ids)
                if self.forbidden_ids is not None
                else None
            ),
            "default": self.default.to_dict() if self.default is not None else None,
        }


class UnorderedSlotGroupRule(object):
    def __init__(
        self,
        slots,             # type: tuple[int, ...]
        min_entries=1,     # type: int
        max_entries=None,  # type: int | None
        entry_rule=None,   # type: SlotRule | None
        mode="always",     # type: str
    ):
        self.slots = tuple(int(s) for s in slots)
        self.min_entries = int(min_entries)
        self.max_entries = len(self.slots) if max_entries is None else int(max_entries)
        self.entry_rule = entry_rule if entry_rule is not None else SlotRule()
        if mode not in ("always", "single_only"):
            raise ValueError("Unsupported unordered slot mode: %r" % (mode,))
        self.mode = mode

    def to_dict(self):
        return {
            "slots": list(self.slots),
            "min_entries": self.min_entries,
            "max_entries": self.max_entries,
            "entry_rule": self.entry_rule.to_dict(),
            "mode": self.mode,
        }


class FieldRule(object):
    def __init__(
        self,
        value_type=float,  # type: type
        min_value=None,    # type: float | int | None
        max_value=None,    # type: float | int | None
        choices=None,      # type: tuple | list | None
        default=None,      # type: object
        required=False,    # type: bool
        editable=True,     # type: bool
        label="",          # type: str
    ):
        self.value_type = value_type
        self.min_value = min_value
        self.max_value = max_value
        self.choices = tuple(choices) if choices is not None else None
        self.default = default
        self.required = bool(required)
        self.editable = bool(editable)
        self.label = ToStr(label)

    def to_dict(self):
        return {
            "value_type": self.value_type.__name__,
            "min_value": self.min_value,
            "max_value": self.max_value,
            "choices": list(self.choices) if self.choices is not None else None,
            "default": self.default,
            "required": self.required,
            "editable": self.editable,
            "label": self.label,
        }


def is_number(value):
    return isinstance(value, _INT_TYPES + (float,)) and not isinstance(value, bool)


def is_finite_number(value):
    return is_number(value) and not math.isnan(value) and not math.isinf(value)


def is_int_value(value):
    return isinstance(value, _INT_TYPES) and not isinstance(value, bool)


def clone_element(elem):
    if isinstance(elem, Input):
        return Input(elem.id, elem.count, aux=elem.aux, is_tag=elem.is_tag)
    if isinstance(elem, Output):
        return Output(elem.id, elem.count, aux=elem.aux, prob=elem.prob)
    raise TypeError("Expected Input or Output, got %r" % (type(elem),))


def _parse_int_slot(raw_slot):
    if is_int_value(raw_slot):
        return int(raw_slot)
    if isinstance(raw_slot, _STR_TYPES):
        text = ToStr(raw_slot).strip()
        if text and (text.isdigit() or (text[0] == "-" and text[1:].isdigit())):
            return int(text)
    return None


def _parse_slots_tuple(raw_slots):
    if isinstance(raw_slots, (tuple, list)):
        parsed = []
        for item in raw_slots:
            slot = _parse_int_slot(item)
            if slot is None:
                return None
            parsed.append(slot)
        return tuple(parsed)
    if isinstance(raw_slots, _STR_TYPES):
        parts = [p.strip() for p in ToStr(raw_slots).split(",") if p.strip()]
        if not parts:
            return None
        parsed = []
        for part in parts:
            slot = _parse_int_slot(part)
            if slot is None:
                return None
            parsed.append(slot)
        return tuple(parsed)
    return None


def _parse_element(raw, is_output, category, label, errors):
    if is_output:
        if isinstance(raw, Output):
            return clone_element(raw)
        if isinstance(raw, _STR_TYPES):
            elem_id = ToStr(raw).strip()
            if not elem_id:
                errors.append("%s 缺少有效 ID" % label)
                return None
            return Output(elem_id, 1, aux=0, prob=1)
        if not isinstance(raw, dict):
            errors.append("%s 数据格式无效" % label)
            return None
        if "tag" in raw:
            errors.append("%s 产出不能使用标签" % label)
            return None
        raw_id = raw.get("id") if "id" in raw else raw.get("item")
        if not isinstance(raw_id, _STR_TYPES) or not ToStr(raw_id).strip():
            errors.append("%s 缺少有效 ID" % label)
            return None
        count = raw.get("count", 1)
        if not is_finite_number(count):
            errors.append("%s 数量必须为有限数值" % label)
            return None
        aux = raw.get("aux", 0)
        if not is_int_value(aux):
            errors.append("%s aux 必须为整数" % label)
            return None
        prob = raw.get("prob", 1)
        if not is_finite_number(prob):
            errors.append("%s 概率必须为有限数值" % label)
            return None
        return Output(ToStr(raw_id).strip(), count, aux=int(aux), prob=float(prob))

    if isinstance(raw, Input):
        return clone_element(raw)
    if isinstance(raw, _STR_TYPES):
        elem_id = ToStr(raw).strip()
        if not elem_id:
            errors.append("%s 缺少有效 ID" % label)
            return None
        return Input(elem_id, 1, aux=-1, is_tag=False)
    if not isinstance(raw, dict):
        errors.append("%s 数据格式无效" % label)
        return None
    is_tag = False
    if "tag" in raw and raw["tag"] is not None:
        raw_id = raw["tag"]
        is_tag = True
    else:
        raw_id = raw.get("item") if "item" in raw else raw.get("id")
        if raw.get("is_tag"):
            is_tag = True
    if not isinstance(raw_id, _STR_TYPES) or not ToStr(raw_id).strip():
        errors.append("%s 缺少有效 ID" % label)
        return None
    count = raw.get("count", 1)
    if not is_finite_number(count):
        errors.append("%s 数量必须为有限数值" % label)
        return None
    aux = raw.get("aux", -1)
    if not is_int_value(aux):
        errors.append("%s aux 必须为整数" % label)
        return None
    return Input(ToStr(raw_id).strip(), count, aux=int(aux), is_tag=is_tag)


def _validate_element(
    elem,
    rule,
    category,
    is_output,
    label,
    errors,
    runtime_check=False,
    stack_multiplier=1,
):
    if not elem.id:
        errors.append("%s ID 不能为空" % label)
        return

    if not is_output and elem.is_tag:
        if category != CategoryType.ITEM:
            errors.append("%s 流体输入不支持标签" % label)
        elif not rule.allow_tag:
            errors.append("%s 不允许使用标签输入" % label)

    if rule.allowed_ids is not None:
        if callable(rule.allowed_ids):
            if not rule.allowed_ids(elem.id):
                errors.append("%s 不允许使用 %s" % (label, elem.id))
        elif elem.id not in rule.allowed_ids:
            errors.append("%s 不允许使用 %s" % (label, elem.id))

    global_forbidden = (
        GLOBAL_FORBIDDEN_OUTPUT_IDS if is_output else GLOBAL_FORBIDDEN_INPUT_IDS
    )
    if elem.id in global_forbidden:
        errors.append("%s 禁止使用 %s" % (label, elem.id))
    elif rule.forbidden_ids is not None and elem.id in rule.forbidden_ids:
        errors.append("%s 禁止使用 %s" % (label, elem.id))

    if not is_output and rule.catalyst:
        elem.count = 0
    else:
        if not is_finite_number(elem.count):
            errors.append("%s 数量必须为有限数值" % label)
            return
        if abs(elem.count) > MAX_INT32:
            errors.append("%s 数量超出 32 位整数范围" % label)
        if rule.min_count is not None and elem.count < rule.min_count:
            errors.append("%s 数量 %s 小于下限 %s" % (label, elem.count, rule.min_count))
        if rule.max_count is not None and elem.count > rule.max_count:
            errors.append("%s 数量 %s 超过上限 %s" % (label, elem.count, rule.max_count))
        if rule.integer_only:
            if int(elem.count) != elem.count:
                errors.append("%s 数量必须为整数，当前为 %s" % (label, elem.count))
            else:
                elem.count = int(elem.count)

    if category == CategoryType.FLUID:
        elem.aux = 0 if is_output else -1
    else:
        min_aux = 0 if is_output else -1
        if elem.aux < min_aux or elem.aux > MAX_INT32:
            errors.append("%s aux 值 %s 超出范围" % (label, elem.aux))
        if not rule.allow_aux:
            expected_aux = 0 if is_output else -1
            if elem.aux != expected_aux:
                errors.append("%s 不允许自定义 aux" % label)

    if is_output:
        if elem.prob <= 0 or elem.prob > 1:
            errors.append("%s 概率 %s 必须在 (0, 1] 范围内" % (label, elem.prob))
        elif not rule.allow_prob and elem.prob != 1:
            errors.append("%s 不允许概率产出" % label)

    if runtime_check:
        _runtime_check_element(
            elem, rule, category, is_output, label, errors, stack_multiplier
        )


def _runtime_check_element(elem, rule, category, is_output, label, errors, stack_multiplier):
    if category == CategoryType.FLUID:
        if elem.id not in Fluids.all_sub():
            errors.append("%s 流体未注册或不是有效流体: %s" % (label, elem.id))
        return
    if category != CategoryType.ITEM:
        return
    if not is_output and elem.is_tag:
        if not GetItemsByTag(elem.id):
            errors.append("%s 标签无匹配物品: %s" % (label, elem.id))
        return
    check_aux = elem.aux if elem.aux >= 0 else 0
    try:
        info = Item(elem.id, check_aux).GetBasicInfo()
    except Exception:
        errors.append("%s 物品不存在或未注册: %s" % (label, elem.id))
        return
    if info is None:
        errors.append("%s 物品不存在或未注册: %s" % (label, elem.id))
        return
    max_stack = getattr(info, "maxStackSize", 64) or 64
    if not (not is_output and rule.catalyst):
        limit = max_stack * max(1, int(stack_multiplier))
        if elem.count > limit:
            errors.append(
                "%s 物品 %s 数量 %s 超过最大堆叠上限 %d" % (label, elem.id, elem.count, limit)
            )


def validate_side(
    raw_ordered,
    raw_unordered,
    ordered_rules,
    unordered_rules,
    is_output,
    errors,
    runtime_check=False,
):
    side_name = "输出" if is_output else "输入"
    if raw_ordered is not None and not isinstance(raw_ordered, dict):
        errors.append("%s 固定槽位必须是字典" % side_name)
        raw_ordered = {}
    if raw_unordered is not None and not isinstance(raw_unordered, dict):
        errors.append("%s 无序槽位必须是字典" % side_name)
        raw_unordered = {}
    raw_ordered = raw_ordered or {}
    raw_unordered = raw_unordered or {}

    allowed_categories = set(ordered_rules.keys()) | set(unordered_rules.keys())
    for raw_cat in set(raw_ordered.keys()) | set(raw_unordered.keys()):
        cat = ToStr(raw_cat)
        if cat not in allowed_categories:
            errors.append("%s 不支持类别 %s" % (side_name, cat))

    ordered_out = {}    # type: dict[str, dict[int, Element]]
    unordered_out = {}  # type: dict[str, dict[tuple[int, ...], list[Element]]]

    norm_raw_ordered = {ToStr(k): v for k, v in raw_ordered.items()}
    norm_raw_unordered = {ToStr(k): v for k, v in raw_unordered.items()}

    for cat in sorted(allowed_categories):
        cat_ordered_rules = ordered_rules.get(cat, {})
        cat_unordered_rules = unordered_rules.get(cat, ())

        slot_to_group = {}
        group_by_sorted_slots = {}
        for group in cat_unordered_rules:
            group_by_sorted_slots[tuple(sorted(group.slots))] = group
            for slot in group.slots:
                slot_to_group[slot] = group

        group_entries = {group: [] for group in cat_unordered_rules}
        cat_ordered_out = {}

        cat_raw_ord = norm_raw_ordered.get(cat)
        if cat_raw_ord is not None:
            if not isinstance(cat_raw_ord, dict):
                errors.append("%s[%s] 必须是字典" % (side_name, cat))
            else:
                for raw_slot, raw_elem in cat_raw_ord.items():
                    if raw_elem is None:
                        continue
                    slot = _parse_int_slot(raw_slot)
                    if slot is None:
                        errors.append("%s[%s] 槽位号无效: %r" % (side_name, cat, raw_slot))
                        continue
                    label = "%s %s:%d" % (side_name, cat, slot)
                    if slot in slot_to_group:
                        elem = _parse_element(raw_elem, is_output, cat, label, errors)
                        if elem is not None:
                            group_entries[slot_to_group[slot]].append((slot, elem))
                    elif slot in cat_ordered_rules:
                        rule = cat_ordered_rules[slot]
                        elem = _parse_element(raw_elem, is_output, cat, label, errors)
                        if elem is None:
                            continue
                        if not rule.editable:
                            if rule.default is None or elem != rule.default:
                                errors.append("%s 已锁定，不可修改" % label)
                                continue
                        cat_ordered_out[slot] = elem
                    else:
                        errors.append("不允许使用 %s" % label)

        cat_raw_unord = norm_raw_unordered.get(cat)
        if cat_raw_unord is not None:
            if not isinstance(cat_raw_unord, dict):
                errors.append("%s无序组[%s] 必须是字典" % (side_name, cat))
            else:
                for raw_slots_key, raw_list in cat_raw_unord.items():
                    slots_tuple = _parse_slots_tuple(raw_slots_key)
                    if slots_tuple is None:
                        errors.append(
                            "%s无序组[%s] 槽位键无效: %r" % (side_name, cat, raw_slots_key)
                        )
                        continue
                    group = group_by_sorted_slots.get(tuple(sorted(slots_tuple)))
                    if group is None:
                        errors.append(
                            "不允许的%s无序槽位组 %s:%s" % (side_name, cat, slots_tuple)
                        )
                        continue
                    if not isinstance(raw_list, (list, tuple)):
                        errors.append(
                            "%s无序组 %s:%s 必须是列表" % (side_name, cat, slots_tuple)
                        )
                        continue
                    for idx, raw_elem in enumerate(raw_list):
                        if raw_elem is None:
                            continue
                        label = "%s无序组 %s:%s[%d]" % (side_name, cat, group.slots, idx)
                        elem = _parse_element(raw_elem, is_output, cat, label, errors)
                        if elem is not None:
                            group_entries[group].append((None, elem))

        for slot, rule in sorted(cat_ordered_rules.items()):
            label = "%s %s:%d" % (side_name, cat, slot)
            if slot not in cat_ordered_out:
                if not rule.editable and rule.default is not None:
                    cat_ordered_out[slot] = clone_element(rule.default)
                elif rule.required:
                    errors.append("缺少必填 %s" % label)
                continue
            _validate_element(
                cat_ordered_out[slot],
                rule,
                cat,
                is_output,
                label,
                errors,
                runtime_check=runtime_check,
                stack_multiplier=1,
            )

        cat_unordered_out = {}
        for group in cat_unordered_rules:
            entries = group_entries[group]
            count = len(entries)
            if count < group.min_entries:
                errors.append(
                    "%s无序组 %s:%s 至少需要 %d 项，当前为 %d 项"
                    % (side_name, cat, group.slots, group.min_entries, count)
                )
            if count > group.max_entries:
                errors.append(
                    "%s无序组 %s:%s 最多允许 %d 项，当前为 %d 项"
                    % (side_name, cat, group.slots, group.max_entries, count)
                )
            if not entries:
                continue
            use_unordered = (
                group.mode == "always"
                or (group.mode == "single_only" and count == 1)
            )
            if use_unordered:
                ordered_tagged = sorted(
                    entries,
                    key=lambda pair: (0, pair[0]) if pair[0] is not None else (1, 0),
                )
                elems = []
                for idx, (slot, elem) in enumerate(ordered_tagged):
                    label = "%s无序组 %s:%s[%d]" % (side_name, cat, group.slots, idx)
                    _validate_element(
                        elem,
                        group.entry_rule,
                        cat,
                        is_output,
                        label,
                        errors,
                        runtime_check=runtime_check,
                        stack_multiplier=len(group.slots),
                    )
                    elems.append(elem)
                cat_unordered_out[group.slots] = elems
            else:
                used_slots = set()
                pending_unassigned = []
                for slot, elem in entries:
                    if slot is not None and slot not in used_slots:
                        used_slots.add(slot)
                        cat_ordered_out[slot] = elem
                    else:
                        pending_unassigned.append(elem)
                free_slots = [s for s in group.slots if s not in used_slots]
                for elem, slot in zip(pending_unassigned, free_slots):
                    cat_ordered_out[slot] = elem
                for slot in group.slots:
                    if slot in cat_ordered_out:
                        label = "%s %s:%d" % (side_name, cat, slot)
                        _validate_element(
                            cat_ordered_out[slot],
                            group.entry_rule,
                            cat,
                            is_output,
                            label,
                            errors,
                            runtime_check=runtime_check,
                            stack_multiplier=1,
                        )

        if cat_ordered_out:
            ordered_out[cat] = cat_ordered_out
        if cat_unordered_out:
            unordered_out[cat] = cat_unordered_out

    return ordered_out or None, unordered_out or None


def iter_side_elements(ordered, unordered):
    for cat, slot_map in (ordered or {}).items():
        for elem in slot_map.values():
            yield cat, elem
    for cat, group_map in (unordered or {}).items():
        for elems in group_map.values():
            for elem in elems:
                yield cat, elem


def validate_int_param(
    raw_value,
    name,
    editable,
    min_value,
    max_value,
    default_value,
    errors,
):
    if not editable:
        if raw_value is not None and raw_value != default_value:
            errors.append("参数 %s 已锁定为 %s，不可修改" % (name, default_value))
        return int(default_value)
    if raw_value is None:
        value = default_value
    else:
        if not is_int_value(raw_value):
            errors.append("参数 %s 必须为整数" % name)
            return int(default_value)
        value = int(raw_value)
    if abs(value) > MAX_INT32:
        errors.append("参数 %s 超出 32 位整数范围" % name)
    if min_value is not None and value < min_value:
        errors.append("参数 %s (%d) 小于下限 %d" % (name, value, min_value))
    if max_value is not None and value > max_value:
        errors.append("参数 %s (%d) 超过上限 %d" % (name, value, max_value))
    return value


def validate_extra_fields(raw_extra, field_rules, errors):
    if raw_extra is not None and not isinstance(raw_extra, dict):
        errors.append("extra 必须为字典")
        raw_extra = {}
    raw_extra = raw_extra or {}
    norm_raw = {ToStr(k): v for k, v in raw_extra.items()}
    for key in norm_raw:
        if key not in field_rules:
            errors.append("不支持的扩展参数: %s" % key)
    result = {}
    for name, rule in sorted(field_rules.items()):
        present = name in norm_raw and norm_raw[name] is not None
        if not rule.editable:
            if present and norm_raw[name] != rule.default:
                errors.append("扩展参数 %s 已锁定，不可修改" % name)
            result[name] = rule.default
            continue
        if not present:
            if rule.required and rule.default is None:
                errors.append("缺少必填扩展参数: %s" % name)
                continue
            result[name] = rule.default
            continue
        val = norm_raw[name]
        if rule.value_type is bool:
            if not isinstance(val, bool):
                errors.append("扩展参数 %s 必须为布尔值" % name)
                continue
        elif rule.value_type is int:
            if not is_int_value(val):
                errors.append("扩展参数 %s 必须为整数" % name)
                continue
            val = int(val)
        elif rule.value_type is float:
            if not is_finite_number(val):
                errors.append("扩展参数 %s 必须为有限数值" % name)
                continue
            val = float(val)
        elif rule.value_type is str:
            if not isinstance(val, _STR_TYPES):
                errors.append("扩展参数 %s 必须为字符串" % name)
                continue
            val = ToStr(val)
        if rule.choices is not None and val not in rule.choices:
            errors.append("扩展参数 %s 取值 %r 不在允许列表内" % (name, val))
        if rule.min_value is not None and val < rule.min_value:
            errors.append("扩展参数 %s (%s) 小于下限 %s" % (name, val, rule.min_value))
        if rule.max_value is not None and val > rule.max_value:
            errors.append("扩展参数 %s (%s) 超过上限 %s" % (name, val, rule.max_value))
        result[name] = val
    return result


def run_global_validators(recipe_cls, normalized, errors):
    for validator in list(_custom_validators):
        validator(recipe_cls, normalized, errors)


def deep_merge_dict(base, patch):
    merged = dict(base)
    for key, val in patch.items():
        if isinstance(val, dict) and isinstance(merged.get(key), dict):
            merged[key] = deep_merge_dict(merged[key], val)
        else:
            merged[key] = val
    return merged


__all__ = [
    "AddForbiddenInputIds",
    "AddForbiddenOutputIds",
    "FieldRule",
    "GLOBAL_FORBIDDEN_INPUT_IDS",
    "GLOBAL_FORBIDDEN_OUTPUT_IDS",
    "MAX_GENERATED_RF_BUDGET",
    "MAX_INT32",
    "RecipeValidationError",
    "RegisterCustomRecipeValidator",
    "RemoveForbiddenInputIds",
    "RemoveForbiddenOutputIds",
    "SlotRule",
    "UnorderedSlotGroupRule",
    "UnregisterCustomRecipeValidator",
]
