# coding=utf-8
import json

from ...define.id_enum import RF
from ..core import (
    Recipe,
    RecipeBase,
    Input,
    Output,
    CategoryType,
    RecipesCollection,
)
from .custom_spec import (
    FieldRule,
    MAX_GENERATED_RF_BUDGET,
    RecipeValidationError,
    SlotRule,
    UnorderedSlotGroupRule,
    deep_merge_dict,
    iter_side_elements,
    run_global_validators,
    validate_extra_fields,
    validate_int_param,
    validate_side,
)


def _export_slot_rules(slot_rules):
    return {
        category: {str(slot): rule.to_dict() for slot, rule in slots.items()}
        for category, slots in slot_rules.items()
    }


def _export_unordered_rules(unordered_rules):
    return {
        category: [group.to_dict() for group in groups]
        for category, groups in unordered_rules.items()
    }


class MachineRecipeBase(Recipe):
    # ---- 玩家自定义配方声明式约束 ----
    allow_player_custom = False
    input_slot_rules = {}        # type: dict[str, dict[int, SlotRule]]
    output_slot_rules = {}       # type: dict[str, dict[int, SlotRule]]
    input_unordered_rules = {}   # type: dict[str, tuple[UnorderedSlotGroupRule, ...]]
    output_unordered_rules = {}  # type: dict[str, tuple[UnorderedSlotGroupRule, ...]]

    min_input_entries = 1
    max_input_entries = None     # type: int | None
    min_consumed_inputs = None   # type: int | None
    min_output_entries = 1
    max_output_entries = None    # type: int | None
    max_total_item_output = None   # type: int | None
    max_total_fluid_output = None  # type: float | None

    editable_tick_duration = True
    min_tick_duration = 1
    max_tick_duration = 72000
    default_tick_duration = 20

    extra_field_rules = {}       # type: dict[str, FieldRule]

    def __init__(
        self,
        inputs=None,  # type: dict[str, dict[int, Input]] | None
        outputs=None,  # type: dict[str, dict[int, Output]] | None
        tick_duration=1,  # type: int
        inputs_unordered=None,  # type: dict[str, dict[tuple[int, ...], list[Input]]] | None
        outputs_unordered=None,  # type: dict[str, dict[tuple[int, ...], list[Output]]] | None
    ):
        Recipe.__init__(self, inputs, outputs, inputs_unordered, outputs_unordered)
        self.tick_duration = tick_duration

    def equals(self, other):
        return (
            type(self) is type(other)
            and Recipe.equals(self, other)
            and self.tick_duration == other.tick_duration
        )

    def GetMachineInputs(self):
        return self.inputs

    def GetMachineOutputs(self):
        return self.outputs

    def GetMachineUnorderedInputs(self):
        # type: () -> dict[str, dict[tuple[int, ...], list[Input]]] | None
        return self.inputs_unordered

    def GetMachineUnorderedOutputs(self):
        # type: () -> dict[str, dict[tuple[int, ...], list[Output]]] | None
        return self.outputs_unordered

    def GetTickDuration(self):
        return self.tick_duration

    def GetRecipeKey(self):
        # type: () -> str
        """返回跨平台稳定的规范化配方键，供覆盖/删除/索引使用。"""
        marshaled = Recipe.Marshal(self)
        payload = {
            "cls": self.cls_name,
            "inputs": marshaled["inputs"],
            "inputs_unordered": marshaled["inputs_unordered"],
            "outputs": self._marshal_outputs_for_key(marshaled["outputs"]),
            "outputs_unordered": marshaled["outputs_unordered"],
        }
        extra = self._marshal_extra()
        if extra:
            payload["extra"] = extra
        return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)

    def _marshal_outputs_for_key(self, outputs_data):
        return outputs_data

    def _marshal_extra(self):
        # type: () -> dict
        return {}

    def _unmarshal_extra(self, extra, raw_data):
        # type: (dict, dict) -> None
        pass

    def Marshal(self):
        # type: () -> dict
        result = Recipe.Marshal(self)
        result["cls"] = self.cls_name
        result["tick_duration"] = self.tick_duration
        extra = self._marshal_extra()
        if extra:
            result["extra"] = extra
        return result

    @classmethod
    def GetEditSpec(cls):
        # type: () -> dict
        """导出可供客户端编辑器 UI 与附属直接消费的 JSON/事件安全约束描述。"""
        return {
            "cls": cls.__name__,
            "recipe_icon_id": cls.recipe_icon_id,
            "kind": cls._recipe_kind(),
            "allow_player_custom": bool(cls.allow_player_custom),
            "input_slot_rules": _export_slot_rules(cls.input_slot_rules),
            "output_slot_rules": _export_slot_rules(cls.output_slot_rules),
            "input_unordered_rules": _export_unordered_rules(cls.input_unordered_rules),
            "output_unordered_rules": _export_unordered_rules(cls.output_unordered_rules),
            "limits": {
                "min_input_entries": cls.min_input_entries,
                "max_input_entries": cls.max_input_entries,
                "min_consumed_inputs": cls.min_consumed_inputs,
                "min_output_entries": cls.min_output_entries,
                "max_output_entries": cls.max_output_entries,
                "max_total_item_output": cls.max_total_item_output,
                "max_total_fluid_output": cls.max_total_fluid_output,
            },
            "tick_duration": {
                "editable": bool(cls.editable_tick_duration),
                "min": cls.min_tick_duration,
                "max": cls.max_tick_duration,
                "default": cls.default_tick_duration,
            },
            "extra_field_rules": {
                name: rule.to_dict() for name, rule in cls.extra_field_rules.items()
            },
        }

    @classmethod
    def _recipe_kind(cls):
        return "base"

    @classmethod
    def _validate_subclass_params(cls, dct, normalized, errors):
        pass

    @classmethod
    def ValidateData(cls, dct, runtime_check=False):
        # type: (dict, bool) -> dict
        """
        按类属性约束严格校验并归一化自定义配方字典。
        校验失败抛出 RecipeValidationError(errors)。
        """
        if not cls.allow_player_custom:
            raise RecipeValidationError(
                ["配方类型 %s 未开放玩家自定义" % cls.__name__]
            )
        if not isinstance(dct, dict):
            raise RecipeValidationError(["配方数据必须为字典"])

        errors = []  # type: list[str]
        inputs, inputs_unordered = validate_side(
            dct.get("inputs"),
            dct.get("inputs_unordered"),
            cls.input_slot_rules,
            cls.input_unordered_rules,
            is_output=False,
            errors=errors,
            runtime_check=runtime_check,
        )
        outputs, outputs_unordered = validate_side(
            dct.get("outputs"),
            dct.get("outputs_unordered"),
            cls.output_slot_rules,
            cls.output_unordered_rules,
            is_output=True,
            errors=errors,
            runtime_check=runtime_check,
        )

        in_elements = list(iter_side_elements(inputs, inputs_unordered))
        out_elements = list(iter_side_elements(outputs, outputs_unordered))
        in_count = len(in_elements)
        consumed_in_count = sum(1 for _, elem in in_elements if elem.count > 0)
        out_count = len(out_elements)

        if cls.min_input_entries is not None and in_count < cls.min_input_entries:
            errors.append(
                "至少需要 %d 项输入，当前为 %d 项" % (cls.min_input_entries, in_count)
            )
        if cls.max_input_entries is not None and in_count > cls.max_input_entries:
            errors.append(
                "最多允许 %d 项输入，当前为 %d 项" % (cls.max_input_entries, in_count)
            )
        if cls.min_consumed_inputs is not None and consumed_in_count < cls.min_consumed_inputs:
            errors.append(
                "至少需要 %d 项被消耗的输入，当前为 %d 项"
                % (cls.min_consumed_inputs, consumed_in_count)
            )
        if cls.min_output_entries is not None and out_count < cls.min_output_entries:
            errors.append(
                "至少需要 %d 项输出，当前为 %d 项" % (cls.min_output_entries, out_count)
            )
        if cls.max_output_entries is not None and out_count > cls.max_output_entries:
            errors.append(
                "最多允许 %d 项输出，当前为 %d 项" % (cls.max_output_entries, out_count)
            )

        if cls.max_total_item_output is not None:
            total_item_out = sum(
                elem.count for cat, elem in out_elements if cat == CategoryType.ITEM
            )
            if total_item_out > cls.max_total_item_output:
                errors.append(
                    "总物品产出数量 %s 超过上限 %s"
                    % (total_item_out, cls.max_total_item_output)
                )
        if cls.max_total_fluid_output is not None:
            total_fluid_out = sum(
                elem.count for cat, elem in out_elements if cat == CategoryType.FLUID
            )
            if total_fluid_out > cls.max_total_fluid_output:
                errors.append(
                    "总流体产出量 %s 超过上限 %s"
                    % (total_fluid_out, cls.max_total_fluid_output)
                )

        tick_duration = validate_int_param(
            dct.get("tick_duration"),
            "tick_duration",
            cls.editable_tick_duration,
            cls.min_tick_duration,
            cls.max_tick_duration,
            cls.default_tick_duration,
            errors,
        )
        extra = validate_extra_fields(dct.get("extra"), cls.extra_field_rules, errors)

        normalized = {
            "inputs": inputs,
            "outputs": outputs,
            "inputs_unordered": inputs_unordered,
            "outputs_unordered": outputs_unordered,
            "tick_duration": tick_duration,
            "extra": extra,
        }
        cls._validate_subclass_params(dct, normalized, errors)
        run_global_validators(cls, normalized, errors)
        if errors:
            raise RecipeValidationError(errors)
        return normalized

    @classmethod
    def _construct_from_base(cls, normalized, raw_data):
        obj = cls.__new__(cls)
        MachineRecipeBase.__init__(
            obj,
            inputs=normalized["inputs"],
            outputs=normalized["outputs"],
            tick_duration=normalized["tick_duration"],
            inputs_unordered=normalized["inputs_unordered"],
            outputs_unordered=normalized["outputs_unordered"],
        )
        obj._unmarshal_extra(normalized.get("extra") or {}, raw_data)
        return obj

    @classmethod
    def Unmarshal(cls, dct, validate=False, runtime_check=False):
        # type: (dict, bool, bool) -> MachineRecipeBase
        if validate:
            normalized = cls.ValidateData(dct, runtime_check=runtime_check)
            return cls._construct_from_base(normalized, dct)
        recipe = Recipe.Unmarshal(dct)
        normalized = {
            "inputs": recipe.inputs,
            "outputs": recipe.outputs,
            "inputs_unordered": recipe.inputs_unordered,
            "outputs_unordered": recipe.outputs_unordered,
            "tick_duration": dct.get("tick_duration", cls.default_tick_duration),
            "extra": dct.get("extra") or {},
        }
        return cls._construct_from_base(normalized, dct)

    @staticmethod
    def UnmarshalAny(dct, validate=False, runtime_check=False):
        # type: (dict, bool, bool) -> MachineRecipeBase
        if not isinstance(dct, dict):
            raise RecipeValidationError(["配方数据必须为字典"])
        cls_name = dct.get("cls")
        if not cls_name:
            raise RecipeValidationError(["配方数据缺少 cls 字段"])
        cls = RecipeBase.GetRecipeCls(cls_name)
        if cls is None or not issubclass(cls, MachineRecipeBase):
            raise RecipeValidationError(["未知的机器配方类型: %r" % (cls_name,)])
        return cls.Unmarshal(dct, validate=validate, runtime_check=runtime_check)

    @staticmethod
    def GetCustomizableRecipeClasses():
        # type: () -> dict[str, type[MachineRecipeBase]]
        return {
            name: cls
            for name, cls in RecipeBase.GetAllRecipeClasses().items()
            if issubclass(cls, MachineRecipeBase) and cls.allow_player_custom
        }

    @staticmethod
    def GetRecipeClassesByIconId(icon_id, customizable_only=False):
        # type: (str, bool) -> list[type[MachineRecipeBase]]
        result = []
        for cls in RecipeBase.GetAllRecipeClasses().values():
            if not issubclass(cls, MachineRecipeBase):
                continue
            if cls.recipe_icon_id != icon_id:
                continue
            if customizable_only and not cls.allow_player_custom:
                continue
            result.append(cls)
        return result

    def WithOverrides(self, patch, runtime_check=False):
        # type: (dict, bool) -> MachineRecipeBase
        """基于当前配方不可变地应用补丁并执行完整严格校验。"""
        if not isinstance(patch, dict):
            raise RecipeValidationError(["补丁数据必须为字典"])
        base_data = self.Marshal()
        for ordered_key, unordered_key, rules in (
            ("inputs", "inputs_unordered", self.input_unordered_rules),
            ("outputs", "outputs_unordered", self.output_unordered_rules),
        ):
            if ordered_key in patch and unordered_key not in patch:
                patched_side = patch.get(ordered_key)
                base_unord = base_data.get(unordered_key)
                if isinstance(patched_side, dict) and isinstance(base_unord, dict):
                    base_unord = dict(base_unord)
                    for cat in patched_side:
                        if cat in rules:
                            base_unord.pop(cat, None)
                    base_data[unordered_key] = base_unord or None
            elif unordered_key in patch and ordered_key not in patch:
                patched_unord = patch.get(unordered_key)
                base_ord = base_data.get(ordered_key)
                if isinstance(patched_unord, dict) and isinstance(base_ord, dict):
                    base_ord = dict(base_ord)
                    for cat in patched_unord:
                        if cat in rules:
                            group_slots = set(
                                s for g in rules[cat] for s in g.slots
                            )
                            cat_slots = base_ord.get(cat)
                            if isinstance(cat_slots, dict):
                                kept = {
                                    k: v for k, v in cat_slots.items()
                                    if int(k) not in group_slots
                                }
                                if kept:
                                    base_ord[cat] = kept
                                else:
                                    base_ord.pop(cat, None)
                    base_data[ordered_key] = base_ord or None
        merged = deep_merge_dict(base_data, patch)
        return self.__class__.Unmarshal(
            merged, validate=True, runtime_check=runtime_check
        )


class MachineRecipe(MachineRecipeBase):
    editable_power_cost = True
    min_power_cost = 0
    max_power_cost = None       # type: int | None
    default_power_cost = 1

    def __init__(
        self,
        inputs=None,  # type: dict[str, dict[int, Input]] | None
        outputs=None,  # type: dict[str, dict[int, Output]] | None
        power_cost=1,  # type: int
        tick_duration=1,  # type: int
        inputs_unordered=None,  # type: dict[str, dict[tuple[int, ...], list[Input]]] | None
        outputs_unordered=None,  # type: dict[str, dict[tuple[int, ...], list[Output]]] | None
    ):
        # type: (dict[str, dict[int, Input]] | None, dict[str, dict[int, Output]] | None, int, int, dict[str, dict[tuple[int, ...], list[Input]]] | None, dict[str, dict[tuple[int, ...], list[Output]]] | None) -> None
        MachineRecipeBase.__init__(
            self, inputs, outputs, tick_duration, inputs_unordered, outputs_unordered
        )
        self.power_cost = power_cost

    def equals(self, other):
        return (
            MachineRecipeBase.equals(self, other)
            and self.power_cost == other.power_cost
        )

    @classmethod
    def _recipe_kind(cls):
        return "machine"

    @classmethod
    def GetEditSpec(cls):
        spec = super(MachineRecipe, cls).GetEditSpec()
        spec["power_cost"] = {
            "editable": bool(cls.editable_power_cost),
            "min": cls.min_power_cost,
            "max": cls.max_power_cost,
            "default": cls.default_power_cost,
        }
        return spec

    @classmethod
    def _validate_subclass_params(cls, dct, normalized, errors):
        normalized["power_cost"] = validate_int_param(
            dct.get("power_cost"),
            "power_cost",
            cls.editable_power_cost,
            cls.min_power_cost,
            cls.max_power_cost,
            cls.default_power_cost,
            errors,
        )

    def Marshal(self):
        result = MachineRecipeBase.Marshal(self)
        result["power_cost"] = self.power_cost
        return result

    @classmethod
    def _construct_from_base(cls, normalized, raw_data):
        obj = cls.__new__(cls)
        MachineRecipe.__init__(
            obj,
            inputs=normalized["inputs"],
            outputs=normalized["outputs"],
            power_cost=normalized["power_cost"],
            tick_duration=normalized["tick_duration"],
            inputs_unordered=normalized["inputs_unordered"],
            outputs_unordered=normalized["outputs_unordered"],
        )
        obj._unmarshal_extra(normalized.get("extra") or {}, raw_data)
        return obj

    @classmethod
    def Unmarshal(cls, dct, validate=False, runtime_check=False):
        # type: (dict, bool, bool) -> MachineRecipe
        if validate:
            normalized = cls.ValidateData(dct, runtime_check=runtime_check)
            return cls._construct_from_base(normalized, dct)
        recipe = Recipe.Unmarshal(dct)
        normalized = {
            "inputs": recipe.inputs,
            "outputs": recipe.outputs,
            "inputs_unordered": recipe.inputs_unordered,
            "outputs_unordered": recipe.outputs_unordered,
            "power_cost": dct.get("power_cost", cls.default_power_cost),
            "tick_duration": dct.get("tick_duration", cls.default_tick_duration),
            "extra": dct.get("extra") or {},
        }
        return cls._construct_from_base(normalized, dct)

    def __repr__(self):
        return (
            "MachineRecipe(%s, %s, %d, %d, inputs_unordered=%s, outputs_unordered=%s)"
            % (
                self.inputs,
                self.outputs,
                self.power_cost,
                self.tick_duration,
                self.inputs_unordered,
                self.outputs_unordered,
            )
        )

    def __hash__(self):
        return hash((tuple(self.inputs or {}), tuple(self.outputs or {})))


class GeneratorRecipe(MachineRecipeBase):
    min_output_entries = 0
    editable_output_power = True
    min_output_power = 1
    max_output_power = None          # type: int | None
    max_total_output_energy = None   # type: int | None
    default_output_power = 1

    def __init__(
        self,
        inputs=None,  # type: dict[str, dict[int, Input]] | None
        output_power=0,  # type: int
        tick_duration=1,  # type: int
        outputs=None,  # type: dict[str, dict[int, Output]] | None
        inputs_unordered=None,  # type: dict[str, dict[tuple[int, ...], list[Input]]] | None
        outputs_unordered=None,  # type: dict[str, dict[tuple[int, ...], list[Output]]] | None
    ):
        _outputs = {}
        if outputs is not None:
            for category, slots in outputs.items():
                if category != CategoryType.ENERGY:
                    _outputs[category] = slots
        _outputs[CategoryType.ENERGY] = {0: Output(RF, output_power)}
        MachineRecipeBase.__init__(
            self, inputs, _outputs, tick_duration, inputs_unordered, outputs_unordered
        )
        self.output_power = output_power

    def equals(self, other):
        return (
            MachineRecipeBase.equals(self, other)
            and self.output_power == other.output_power
        )

    @classmethod
    def _recipe_kind(cls):
        return "generator"

    @classmethod
    def GetEditSpec(cls):
        spec = super(GeneratorRecipe, cls).GetEditSpec()
        spec["output_power"] = {
            "editable": bool(cls.editable_output_power),
            "min": cls.min_output_power,
            "max": cls.max_output_power,
            "max_total_energy": cls.max_total_output_energy,
            "default": cls.default_output_power,
        }
        return spec

    @classmethod
    def _validate_subclass_params(cls, dct, normalized, errors):
        output_power = validate_int_param(
            dct.get("output_power"),
            "output_power",
            cls.editable_output_power,
            cls.min_output_power,
            cls.max_output_power,
            cls.default_output_power,
            errors,
        )
        normalized["output_power"] = output_power
        total_energy = output_power * normalized["tick_duration"]
        if total_energy > MAX_GENERATED_RF_BUDGET:
            errors.append("单批总发电量超出存储上限")
        elif (
            cls.max_total_output_energy is not None
            and total_energy > cls.max_total_output_energy
        ):
            errors.append(
                "单批总发电量 %d RF 超过上限 %d RF"
                % (total_energy, cls.max_total_output_energy)
            )

    def _strip_energy_from_marshaled_outputs(self, outputs_data):
        if not outputs_data:
            return None
        cleaned = {
            cat: slots
            for cat, slots in outputs_data.items()
            if cat != CategoryType.ENERGY
        }
        return cleaned or None

    def _marshal_outputs_for_key(self, outputs_data):
        return self._strip_energy_from_marshaled_outputs(outputs_data)

    def Marshal(self):
        result = MachineRecipeBase.Marshal(self)
        result["outputs"] = self._strip_energy_from_marshaled_outputs(result.get("outputs"))
        result["output_power"] = self.output_power
        return result

    @classmethod
    def _construct_from_base(cls, normalized, raw_data):
        obj = cls.__new__(cls)
        GeneratorRecipe.__init__(
            obj,
            inputs=normalized["inputs"],
            output_power=normalized["output_power"],
            tick_duration=normalized["tick_duration"],
            outputs=normalized["outputs"],
            inputs_unordered=normalized["inputs_unordered"],
            outputs_unordered=normalized["outputs_unordered"],
        )
        obj._unmarshal_extra(normalized.get("extra") or {}, raw_data)
        return obj

    @classmethod
    def Unmarshal(cls, dct, validate=False, runtime_check=False):
        # type: (dict, bool, bool) -> GeneratorRecipe
        if validate:
            normalized = cls.ValidateData(dct, runtime_check=runtime_check)
            return cls._construct_from_base(normalized, dct)
        recipe = Recipe.Unmarshal(dct)
        normalized = {
            "inputs": recipe.inputs,
            "outputs": recipe.outputs,
            "inputs_unordered": recipe.inputs_unordered,
            "outputs_unordered": recipe.outputs_unordered,
            "output_power": dct.get("output_power", cls.default_output_power),
            "tick_duration": dct.get("tick_duration", cls.default_tick_duration),
            "extra": dct.get("extra") or {},
        }
        return cls._construct_from_base(normalized, dct)

    def __repr__(self):
        return (
            "GeneratorRecipe(%s, %s, %d, %d, inputs_unordered=%s, outputs_unordered=%s)"
            % (
                self.inputs,
                self.outputs,
                self.output_power,
                self.tick_duration,
                self.inputs_unordered,
                self.outputs_unordered,
            )
        )

    def __hash__(self):
        return hash(
            (tuple(self.inputs or {}), tuple(self.outputs or {}), self.tick_duration)
        )


__all__ = [
    "CategoryType",
    "FieldRule",
    "GeneratorRecipe",
    "Input",
    "MachineRecipe",
    "MachineRecipeBase",
    "Output",
    "RecipeValidationError",
    "RecipesCollection",
    "SlotRule",
    "UnorderedSlotGroupRule",
]
