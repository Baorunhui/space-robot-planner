# rover_v1

Shared contract directory for `space-robot-planner` v1.0.

## Contents
- `contracts/`: canonical `catalog.json` (v0.3), `bindings.json`, `event_params.json`.
- `examples/`: offline interface examples `01_request.json` through `08_prepared.json`.
- `check.py`: standard-library integrity verifier (`python rover_v1/check.py`).
- `ports.py`: shared constants, error codes, handler mapping, and contract loaders.

## Rules
- All modules read contracts from `rover_v1/contracts/` instead of maintaining duplicate tables.
- Examples carry `fixture: true` and must never be dispatched to real hardware.
- Interface changes to required fields, units, or enums must be approved by the lead before editing.
