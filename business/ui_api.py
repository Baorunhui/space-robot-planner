"""Authenticated management API used by the OpenWebUI flight console."""
from __future__ import annotations

import json
import os
from collections import Counter
from datetime import datetime, timedelta, timezone
from functools import wraps
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from flask import Blueprint, jsonify, request

from business.atomic_events import event_catalog, reset_event, set_event_override
from business.paths import CONFIG_DIR, EXPORT_DIR, RAG_DATA_DIR
from business.runtime_config import (
    command_overrides,
    constraint_schema,
    constraint_values,
    reset_command_override,
    reset_constraints,
    reset_terrain,
    save_command_override,
    terrain_config,
    update_constraints,
    update_terrain,
)


ui = Blueprint("flight_ui", __name__, url_prefix="/ui")
UTC8 = timezone(timedelta(hours=8))
RAG_URL = os.getenv("RAG_SEARCH_URL", "http://127.0.0.1:8765").rstrip("/")
OPENWEBUI_URL = os.getenv("OPENWEBUI_URL", "http://127.0.0.1:8080").rstrip("/")


def _http_json(url: str, *, method: str = "GET", body: Any = None,
               headers: dict[str, str] | None = None, timeout: int = 4) -> tuple[int, Any]:
    payload = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
    merged = {"Content-Type": "application/json", **(headers or {})}
    req = Request(url, data=payload, headers=merged, method=method)
    try:
        with urlopen(req, timeout=timeout) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        try:
            detail = json.loads(exc.read().decode("utf-8"))
        except Exception:
            detail = {"error": str(exc)}
        return exc.code, detail
    except (URLError, TimeoutError, OSError) as exc:
        return 503, {"error": str(exc)}


def _user() -> dict[str, Any] | None:
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return None
    status, data = _http_json(
        f"{OPENWEBUI_URL}/api/v1/auths/",
        headers={"Authorization": auth},
        timeout=3,
    )
    return data if status == 200 and isinstance(data, dict) else None


def authenticated(admin: bool = False):
    def decorate(function):
        @wraps(function)
        def wrapped(*args, **kwargs):
            user = _user()
            if user is None:
                return jsonify({"error": "登录状态无效，请重新登录"}), 401
            if admin and user.get("role") != "admin":
                return jsonify({"error": "只有管理员可以修改系统配置"}), 403
            return function(*args, **kwargs)
        return wrapped
    return decorate


def _dir_size(path: Path) -> int:
    return sum(item.stat().st_size for item in path.rglob("*") if item.is_file()) if path.exists() else 0


def _load_json_lines(path: Path):
    if not path.exists():
        return
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            try:
                value = json.loads(line)
                if isinstance(value, dict):
                    yield value
            except json.JSONDecodeError:
                continue


def _knowledge_summary() -> dict[str, Any]:
    documents_path = RAG_DATA_DIR / "processed" / "documents.jsonl"
    memory_path = RAG_DATA_DIR / "task_memory" / "chunks.jsonl"
    reports_path = RAG_DATA_DIR / "processed" / "report.json"
    report = {}
    try:
        report = json.loads(reports_path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        pass

    source_labels = {
        "02_nasa_standards": "NASA 标准与手册",
        "10_nasa_llis": "NASA 经验教训库",
        "11_project_cases": "项目任务历史",
    }
    counts: Counter[str] = Counter()
    chunks: Counter[str] = Counter()
    characters: Counter[str] = Counter()
    recent = []
    for row in _load_json_lines(documents_path):
        source = str(row.get("source", "unknown"))
        counts[source] += 1
        chunks[source] += int(row.get("chunks", 0) or 0)
        characters[source] += int(row.get("characters", 0) or 0)
        if len(recent) < 8:
            recent.append({key: row.get(key) for key in ("document_id", "source", "title", "url", "chunks")})
    memory_docs: dict[str, dict] = {}
    for row in _load_json_lines(memory_path):
        source = str(row.get("source", "11_project_cases"))
        chunks[source] += 1
        characters[source] += len(str(row.get("text", "")))
        doc_id = str(row.get("document_id", ""))
        if doc_id and doc_id not in memory_docs:
            memory_docs[doc_id] = row
    counts["11_project_cases"] += len(memory_docs)

    sources = [{
        "id": source,
        "name": source_labels.get(source, source),
        "documents": counts[source],
        "chunks": chunks[source],
        "characters": characters[source],
        "purpose": {
            "02_nasa_standards": "任务与运行工程原则、术语和标准要求",
            "10_nasa_llis": "历史失效、异常处置和任务经验",
            "11_project_cases": "与当前指令编排直接相关的场景案例",
        }.get(source, "领域知识"),
    } for source in sorted(set(counts) | set(chunks))]
    return {
        "totals": {
            "documents": sum(counts.values()),
            "chunks": sum(chunks.values()),
            "characters": sum(characters.values()),
            "indexed_points": report.get("chunks", sum(chunks.values())),
        },
        "sources": sources,
        "recent_documents": recent + [
            {"document_id": doc_id, "source": "11_project_cases", "title": row.get("title"), "url": None, "chunks": 1}
            for doc_id, row in list(memory_docs.items())[:8]
        ],
        "storage": {
            "raw_bytes": _dir_size(RAG_DATA_DIR / "raw"),
            "processed_bytes": _dir_size(RAG_DATA_DIR / "processed") + _dir_size(RAG_DATA_DIR / "task_memory"),
            "index_bytes": _dir_size(RAG_DATA_DIR / "vector_index"),
        },
        "readonly": True,
    }


def _apply_saved_overrides() -> None:
    for family, values in command_overrides().items():
        if family not in {"arm", "mission"} or not isinstance(values, dict):
            continue
        for name, override in values.items():
            try:
                set_event_override(family, name, override)
            except ValueError:
                continue


_apply_saved_overrides()


@ui.get("/status")
@authenticated()
def status():
    rag_status, rag = _http_json(f"{RAG_URL}/health", timeout=3)
    weights = Path(os.getenv("RAG_MODEL_DIR", "/backend/model_layer/weights"))
    model_entries = sorted(item.name for item in weights.iterdir()) if weights.exists() else []
    return jsonify({
        "backend": {"status": "online", "service": "任务规划与约束服务"},
        "llm": {
            "status": "configured" if os.getenv("OPENAI_API_KEY") else "unconfigured",
            "name": os.getenv("LLM_MODEL", "外部大语言模型"),
            "endpoint": os.getenv("OPENAI_API_BASE_URL", "").split("//")[-1].split("/")[0],
        },
        "rag": {
            "status": "online" if rag_status == 200 else "offline",
            "collection": rag.get("collection"),
            "points": rag.get("points", 0),
        },
        "local_models": {"status": "available" if model_entries else "missing", "entries": model_entries},
        "config": {"path": str(CONFIG_DIR), "persistent": True},
        "updated_at": datetime.now(UTC8).isoformat(timespec="seconds"),
    })


@ui.get("/knowledge/summary")
@authenticated()
def knowledge_summary():
    return jsonify(_knowledge_summary())


@ui.post("/knowledge/search")
@authenticated()
def knowledge_search():
    body = request.get_json(silent=True) or {}
    query = str(body.get("query", "")).strip()
    if len(query) < 2:
        return jsonify({"error": "请输入至少两个字符"}), 400
    status_code, data = _http_json(f"{RAG_URL}/search", method="POST", body={
        "query": query, "top_k": min(max(int(body.get("top_k", 5)), 1), 10),
        "candidates": 30, "rerank": True,
    }, timeout=60)
    return jsonify(data), status_code


@ui.get("/config/constraints")
@authenticated()
def get_constraints():
    return jsonify({"items": constraint_schema(), "terrain": terrain_config()})


@ui.put("/config/constraints")
@authenticated(admin=True)
def put_constraints():
    try:
        return jsonify({"items": update_constraints((request.get_json(silent=True) or {}).get("values"))})
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@ui.delete("/config/constraints")
@authenticated(admin=True)
def delete_constraints():
    return jsonify({"items": reset_constraints()})


@ui.put("/config/terrain")
@authenticated(admin=True)
def put_terrain():
    try:
        return jsonify({"terrain": update_terrain((request.get_json(silent=True) or {}).get("terrain"))})
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@ui.delete("/config/terrain")
@authenticated(admin=True)
def delete_terrain():
    return jsonify({"terrain": reset_terrain()})


@ui.get("/config/commands")
@authenticated()
def get_commands():
    return jsonify({"families": event_catalog(), "editable": True})


@ui.put("/config/commands/<family>/<name>")
@authenticated(admin=True)
def put_command(family: str, name: str):
    try:
        values = request.get_json(silent=True) or {}
        effective = set_event_override(family, name, values)
        save_command_override(family, name, values)
        return jsonify({"event": effective})
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@ui.delete("/config/commands/<family>/<name>")
@authenticated(admin=True)
def delete_command(family: str, name: str):
    try:
        effective = reset_event(family, name)
        reset_command_override(family, name)
        return jsonify({"event": effective})
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@ui.get("/results")
@authenticated()
def results():
    files = []
    if EXPORT_DIR.exists():
        for path in sorted(EXPORT_DIR.glob("*.xlsx"), key=lambda item: item.stat().st_mtime, reverse=True)[:30]:
            files.append({
                "name": path.name, "size": path.stat().st_size,
                "created_at": datetime.fromtimestamp(path.stat().st_mtime, UTC8).isoformat(timespec="seconds"),
                "url": f"/backend/downloads/{path.name}",
            })
    return jsonify({"files": files})


@ui.get("/acceptance")
@authenticated()
def acceptance_results():
    """Expose only the fixed acceptance result set to the authenticated UI."""
    result_dir = Path(__file__).resolve().parents[1] / "acceptance" / "results" / "final"
    try:
        summary = json.loads((result_dir / "summary.json").read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return jsonify({"error": "尚未生成验收测试结果"}), 404
    summary["downloads"] = [
        {"name": "验收测试明细.xlsx", "url": "/backend/downloads/acceptance/验收测试明细.xlsx"},
        {"name": "成果验收测试报告.docx", "url": "/backend/downloads/acceptance/成果验收测试报告.docx"},
    ]
    return jsonify(summary)


def scenario_defaults(kind: str, now: datetime | None = None) -> tuple[str, dict[str, Any]]:
    """Build one trusted planning context using the current UI defaults."""
    if kind not in {"rover_stop", "rover_navigation", "rover_sample", "satellite_imaging"}:
        raise ValueError("未知任务场景")
    now = now or datetime.now(UTC8).replace(microsecond=0)
    cfg = constraint_values()
    terrain = terrain_config()
    window_end = now + timedelta(minutes=cfg["uplink_window_minutes"])
    uplink = [{"start": now.isoformat(timespec="seconds"), "end": window_end.isoformat(timespec="seconds")}]
    base_state = {
        "position": terrain["start"], "energy": cfg["initial_energy"], "energy_floor": cfg["energy_floor"],
        "energy_capacity": cfg["energy_capacity"], "compute_capacity": cfg["compute_capacity"],
        "sample_capacity": cfg["sample_capacity"], "sample_used": 0,
        "data_capacity": cfg["data_capacity"], "stored_data": 0,
        "arm": "stowed", "drive": "stopped",
    }
    environment = {
        "width": terrain["width"], "height": terrain["height"], "blocked": terrain["blocked"],
        "arm_forbidden_cells": terrain["arm_forbidden"], "arm_sweeps": {"rock_A": [terrain["start"]]},
    }
    common = {"start_at": now.isoformat(timespec="seconds"), "uplink_windows": uplink,
              "solar_charge_e_per_min": cfg["solar_charge_per_min"]}
    hour = [{"start": now.isoformat(timespec="seconds"), "end": (now + timedelta(hours=1)).isoformat(timespec="seconds")}]
    if kind == "rover_stop":
        return "月球车停车", {**common, "scenario": "rover", "task_id": "web-rover-stop",
            "initial_state": {**base_state, "drive": "moving"}, "environment": environment,
            "goal_state": {"drive": "stopped", "position": terrain["start"]}}
    if kind == "rover_navigation":
        return "月球车绕障导航", {**common, "scenario": "rover", "task_id": "web-rover-navigation",
            "initial_state": base_state, "environment": environment, "illumination_windows": hour,
            "goal_state": {"position": terrain["target"], "arm": "stowed"}}
    if kind == "rover_sample":
        return "月球车采样入仓", {**common, "scenario": "rover", "task_id": "web-rover-sample",
            "initial_state": base_state, "environment": environment, "illumination_windows": hour,
            "observation_windows": hour,
            "goal_state": {"sample_used": 1, "held_sample": 0, "arm": "stowed", "position": terrain["start"]}}
    satellite_state = {key: base_state[key] for key in ("energy", "energy_floor", "energy_capacity", "compute_capacity", "data_capacity", "stored_data")}
    return "光学卫星成像下传", {**common, "scenario": "optical_satellite", "task_id": "web-satellite-image",
        "initial_state": satellite_state, "environment": {"allowed_pointing": {"az_deg": 35, "el_deg": 20}},
        "observation_windows": [{"start": (now + timedelta(minutes=10)).isoformat(timespec="seconds"), "end": (now + timedelta(minutes=15)).isoformat(timespec="seconds")}],
        "downlink_windows": [{"start": (now + timedelta(minutes=20)).isoformat(timespec="seconds"), "end": (now + timedelta(minutes=30)).isoformat(timespec="seconds")}],
        "goal_state": {"downlinked_data": 1, "stored_data": 0, "payloads_on": []}}
