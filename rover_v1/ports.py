"""Shared public types, constants, error codes, and contract loaders for rover_v1."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

CONTRACT_VERSION = "1.0"
CATALOG_VERSION = "0.3"

ROOT_DIR = Path(__file__).resolve().parent
CONTRACTS_DIR = ROOT_DIR / "contracts"
EXAMPLES_DIR = ROOT_DIR / "examples"

RUN_STATUSES = (
    "queued",
    "running",
    "stopping",
    "succeeded",
    "failed",
    "cancelled",
    "unknown",
)

RECEIPT_STATUSES = (
    "accepted",
    "running",
    "succeeded",
    "failed",
    "cancelled",
    "unknown",
)

CONSTRAINT_CATEGORIES = (
    "time",
    "energy",
    "motion",
    "capacity",
    "terrain",
    "light",
    "compute",
)

ERROR_CODES = (
    "NEED_INPUT",
    "UNSUPPORTED",
    "STALE_STATE",
    "TERRAIN_BLOCKED",
    "LOW_ENERGY",
    "NO_WINDOW",
    "INTERLOCK",
    "TIMEOUT",
    "DEVICE_LOST",
    "PARAM_INVALID",
)

EVENT_HANDLER_MAP = {
    "GO_TO": "drive",
    "FOLLOW_ROUTE": "drive",
    "STOP": "drive",
    "HOLD": "drive",
    "ARM_MOVE": "arm",
    "SAMPLE": "arm",
    "STORE": "arm",
    "ACQUIRE": "camera",
    "POWER_SET": "power",
    "DEVICE_CONFIG": "power",
}


class ContractError(ValueError):
    """Raised when a plan, command, or receipt violates rover_v1 contracts."""

    def __init__(self, code: str, detail: str, event_id: str | None = None) -> None:
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail
        self.event_id = event_id

    def to_issue(self) -> dict[str, Any]:
        issue: dict[str, Any] = {"code": self.code, "detail": self.detail}
        if self.event_id is not None:
            issue["event_id"] = self.event_id
        return issue


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def load_catalog() -> dict[str, Any]:
    return load_json(CONTRACTS_DIR / "catalog.json")


def load_bindings() -> dict[str, Any]:
    return load_json(CONTRACTS_DIR / "bindings.json")


def load_event_params() -> dict[str, Any]:
    return load_json(CONTRACTS_DIR / "event_params.json")


def load_example(name: str) -> Any:
    return load_json(EXAMPLES_DIR / name)
