"""Runtime paths shared by business services."""
from __future__ import annotations

import os
from pathlib import Path


EXPORT_DIR = Path(
    os.getenv("FLIGHT_EXPORT_DIR", "/backend/data/openwebui_data/flight_exports")
)

CONFIG_DIR = Path(
    os.getenv("FLIGHT_CONFIG_DIR", "/backend/data/openwebui_data/flight_config")
)

RAG_DATA_DIR = Path(
    os.getenv("RAG_DATA_DIR", "/backend/data/RAG_data")
)
