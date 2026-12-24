# execution/runner

Command compiler (`03 -> 04`) and execution runner (`start` / `status` / `cancel` -> `05`).

## Environment
- Python 3.10+ (standard library only for offline compilation and demo).
- Reads contracts exclusively from `rover_v1/contracts/`.

## Demo command
```bash
python -m execution.runner.demo --fixtures rover_v1/examples --out out/runner
```

## Boundaries & pending integration
- Offline demo uses `allow_fixture=True` and a stub handler for `drive`/`arm`/`camera` to simulate `E02` failure blocking `E03`.
- Real compilation/execution rejects `fixture=true` by default.
- Pending: real `drive` (刘沛), `arm`/`camera` (刘梓昂), `planner_v1` (兰睿喆), HTTP Flask Blueprint (`/ui/rover/v1`), and standalone ROS worker process on `127.0.0.1:18766`.
