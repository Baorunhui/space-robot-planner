"""Small, validated runtime configuration used by the web management UI.

Only a deliberately narrow set of planning defaults is editable.  The files
live in the persistent OpenWebUI data directory, while source-code rules remain
read-only.
"""
from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from threading import RLock
from typing import Any

from business.paths import CONFIG_DIR


LOCK = RLock()
CONSTRAINT_PATH = CONFIG_DIR / "constraints.json"
COMMAND_PATH = CONFIG_DIR / "command_overrides.json"
TERRAIN_PATH = CONFIG_DIR / "terrain.json"

DEFAULT_CONSTRAINTS: dict[str, dict[str, Any]] = {
    "initial_energy": {"value": 90.0, "min": 0.0, "max": 100.0, "unit": "能源点", "label": "初始能源"},
    "energy_capacity": {"value": 100.0, "min": 1.0, "max": 100.0, "unit": "能源点", "label": "能源容量"},
    "energy_floor": {"value": 20.0, "min": 0.0, "max": 100.0, "unit": "能源点", "label": "最低能源余量"},
    "compute_capacity": {"value": 100, "min": 1, "max": 100, "unit": "算力点", "label": "计算资源上限"},
    "sample_capacity": {"value": 3, "min": 0, "max": 10, "unit": "份", "label": "样品容量"},
    "data_capacity": {"value": 10, "min": 0, "max": 100, "unit": "数据单元", "label": "数据容量"},
    "solar_charge_per_min": {"value": 2.0, "min": 0.0, "max": 10.0, "unit": "能源点/分钟", "label": "光照充能速率"},
    "min_sun_altitude_deg": {"value": 10.0, "min": -90.0, "max": 90.0, "unit": "°", "label": "最低太阳高度角"},
    "uplink_window_minutes": {"value": 10, "min": 1, "max": 60, "unit": "分钟", "label": "默认发报窗口"},
}

DEFAULT_TERRAIN: dict[str, Any] = {
    "width": 10,
    "height": 10,
    "start": [1, 1],
    "target": [8, 8],
    "blocked": [[3, 1], [3, 2], [3, 3], [4, 3], [5, 3]],
    "arm_forbidden": [[6, 6], [6, 7]],
}


def _read(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return deepcopy(default)


def _write(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def constraint_schema() -> dict[str, dict[str, Any]]:
    with LOCK:
        saved = _read(CONSTRAINT_PATH, {})
        result = deepcopy(DEFAULT_CONSTRAINTS)
        for key, item in result.items():
            if key in saved:
                item["value"] = saved[key]
        return result


def constraint_values() -> dict[str, int | float]:
    return {key: item["value"] for key, item in constraint_schema().items()}


def update_constraints(values: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(values, dict) or not values:
        raise ValueError("配置更新必须是非空对象")
    schema = constraint_schema()
    unknown = set(values) - set(schema)
    if unknown:
        raise ValueError(f"不允许修改的配置项：{', '.join(sorted(unknown))}")
    current = {key: item["value"] for key, item in schema.items()}
    for key, value in values.items():
        item = schema[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{item['label']}必须是数值")
        if not item["min"] <= value <= item["max"]:
            raise ValueError(f"{item['label']}必须在 {item['min']}～{item['max']} 之间")
        if isinstance(DEFAULT_CONSTRAINTS[key]["value"], int):
            if int(value) != value:
                raise ValueError(f"{item['label']}必须是整数")
            value = int(value)
        current[key] = value
    if current["energy_floor"] > current["initial_energy"]:
        raise ValueError("最低能源余量不能高于初始能源")
    if current["initial_energy"] > current["energy_capacity"]:
        raise ValueError("初始能源不能高于能源容量")
    with LOCK:
        _write(CONSTRAINT_PATH, current)
    return constraint_schema()


def reset_constraints() -> dict[str, dict[str, Any]]:
    with LOCK:
        _write(CONSTRAINT_PATH, {key: value["value"] for key, value in DEFAULT_CONSTRAINTS.items()})
    return constraint_schema()


def _cell(value: Any, field: str, width: int, height: int) -> list[int]:
    if (
        not isinstance(value, (list, tuple)) or len(value) != 2
        or any(isinstance(item, bool) or not isinstance(item, int) for item in value)
    ):
        raise ValueError(f"{field} 必须是两个整数坐标")
    cell = [int(value[0]), int(value[1])]
    if not 0 <= cell[0] < width or not 0 <= cell[1] < height:
        raise ValueError(f"{field} 超出地图范围")
    return cell


def validate_terrain(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError("地形配置必须是对象")
    width, height = value.get("width", 10), value.get("height", 10)
    if width != 10 or height != 10:
        raise ValueError("当前地形图固定为 10×10 网格")
    result = {"width": width, "height": height}
    result["start"] = _cell(value.get("start"), "起点", width, height)
    result["target"] = _cell(value.get("target"), "目标格", width, height)
    for key, label in (("blocked", "不可通行区"), ("arm_forbidden", "机械臂禁入区")):
        cells = value.get(key, [])
        if not isinstance(cells, list) or len(cells) > width * height:
            raise ValueError(f"{label}配置无效")
        normalized = [_cell(cell, label, width, height) for cell in cells]
        if len({tuple(cell) for cell in normalized}) != len(normalized):
            raise ValueError(f"{label}存在重复坐标")
        result[key] = normalized
    blocked = {tuple(cell) for cell in result["blocked"]}
    forbidden = {tuple(cell) for cell in result["arm_forbidden"]}
    if blocked & forbidden:
        raise ValueError("不可通行区与机械臂禁入区不能重叠")
    if tuple(result["start"]) in blocked | forbidden:
        raise ValueError("起点必须位于可通行且允许机械臂工作的格子")
    if tuple(result["target"]) in blocked:
        raise ValueError("目标格不能设为不可通行")
    if result["start"] == result["target"]:
        raise ValueError("起点和目标格不能相同")
    return result


def terrain_config() -> dict[str, Any]:
    with LOCK:
        value = _read(TERRAIN_PATH, DEFAULT_TERRAIN)
    try:
        return validate_terrain(value)
    except ValueError:
        return deepcopy(DEFAULT_TERRAIN)


def update_terrain(value: Any) -> dict[str, Any]:
    terrain = validate_terrain(value)
    with LOCK:
        _write(TERRAIN_PATH, terrain)
    return terrain


def reset_terrain() -> dict[str, Any]:
    with LOCK:
        _write(TERRAIN_PATH, DEFAULT_TERRAIN)
    return terrain_config()


def command_overrides() -> dict[str, Any]:
    with LOCK:
        value = _read(COMMAND_PATH, {"arm": {}, "mission": {}})
        return value if isinstance(value, dict) else {"arm": {}, "mission": {}}


def save_command_override(family: str, name: str, value: dict[str, Any]) -> None:
    if family not in {"arm", "mission"}:
        raise ValueError("事件类型必须是 arm 或 mission")
    with LOCK:
        data = command_overrides()
        data.setdefault("arm", {})
        data.setdefault("mission", {})
        data[family][name] = value
        _write(COMMAND_PATH, data)


def reset_command_override(family: str, name: str) -> None:
    with LOCK:
        data = command_overrides()
        if isinstance(data.get(family), dict):
            data[family].pop(name, None)
        _write(COMMAND_PATH, data)
