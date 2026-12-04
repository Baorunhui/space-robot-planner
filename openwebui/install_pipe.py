#!/usr/bin/env python3
"""Install/update the flight-planning Pipe in the running Open WebUI database.

Run inside the Open WebUI container, where the project is mounted at /backend:
    docker exec open-webui python /backend/openwebui/install_pipe.py
Then restart Open WebUI so its in-memory function registry is refreshed.
"""
from pathlib import Path
import os
import sys

sys.path.insert(0, "/app/backend")

# Open WebUI's start script may generate/export this only in PID 1 after the
# container itself was created. Reuse it without ever printing the value.
if not os.environ.get("WEBUI_SECRET_KEY"):
    for item in Path("/proc/1/environ").read_bytes().split(b"\0"):
        if item.startswith(b"WEBUI_SECRET_KEY="):
            value = item.split(b"=", 1)[1].decode()
            if value:
                os.environ["WEBUI_SECRET_KEY"] = value
                break
if not os.environ.get("WEBUI_SECRET_KEY"):
    key_file = Path("/app/backend/.webui_secret_key")
    if key_file.is_file():
        os.environ["WEBUI_SECRET_KEY"] = key_file.read_text(encoding="utf-8").strip()

from open_webui.models.functions import FunctionForm, FunctionMeta, Functions
from open_webui.models.users import Users
from open_webui.utils.plugin import load_function_module_by_id, replace_imports


FUNCTION_ID = "flight_constraint_planner"
SOURCE = Path("/backend/openwebui/functions/flight_constraint_pipe.py")


def main() -> None:
    content = replace_imports(SOURCE.read_text(encoding="utf-8"))
    _, function_type, manifest = load_function_module_by_id(FUNCTION_ID, content=content)
    if function_type != "pipe":
        raise SystemExit(f"Expected pipe, got {function_type}")

    existing = Functions.get_function_by_id(FUNCTION_ID)
    functions = Functions.get_functions()
    if existing:
        owner = existing.user_id
    elif functions:
        owner = functions[0].user_id
    else:
        user = Users.get_first_user()
        if not user:
            raise SystemExit("Open WebUI has no user yet")
        owner = user.id

    form = FunctionForm(
        id=FUNCTION_ID,
        name="飞控约束规划",
        content=content,
        meta=FunctionMeta(
            description="在网页对话中展示原生 RAG 来源、数值化规则校核、原子事件计划和可下载实际指令表。",
            manifest=manifest,
        ),
    )
    if existing:
        result = Functions.update_function_by_id(
            FUNCTION_ID,
            {**form.model_dump(exclude={"id"}), "type": function_type, "is_active": True},
        )
        action = "updated"
    else:
        result = Functions.insert_new_function(owner, function_type, form)
        if result:
            result = Functions.update_function_by_id(FUNCTION_ID, {"is_active": True})
        action = "created"
    if not result:
        raise SystemExit("Failed to write Open WebUI function record")
    print(f"{action}: {FUNCTION_ID}; active={result.is_active}; type={result.type}")


if __name__ == "__main__":
    main()
