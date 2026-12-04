"""Grid terrain validation and shortest passable route generation."""
from __future__ import annotations

from collections import deque
from typing import Any

from constraint_engine.common import InputError


Cell = tuple[int, int]


def parse_cell(value: Any, field: str) -> Cell:
    if not isinstance(value, list) or len(value) != 2 or any(isinstance(v, bool) or not isinstance(v, int) for v in value):
        raise InputError(f"{field} must be [x, y] integers")
    return value[0], value[1]


def parse_cells(value: Any, field: str) -> list[Cell]:
    if not isinstance(value, list) or len(value) > 1000:
        raise InputError(f"{field} must be a list of cells")
    return [parse_cell(item, f"{field}[{index}]") for index, item in enumerate(value)]


def passable(cell: Cell, environment: dict[str, Any]) -> bool:
    return (
        0 <= cell[0] < environment["width"]
        and 0 <= cell[1] < environment["height"]
        and cell not in environment["blocked"]
    )


def shortest_route(start: Cell, goal: Cell, environment: dict[str, Any]) -> list[Cell] | None:
    if not passable(start, environment) or not passable(goal, environment):
        return None
    queue = deque([start])
    parents: dict[Cell, Cell | None] = {start: None}
    while queue:
        current = queue.popleft()
        if current == goal:
            route = []
            while current is not None:
                route.append(current)
                current = parents[current]
            return list(reversed(route))
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nxt = current[0] + dx, current[1] + dy
            if nxt not in parents and passable(nxt, environment):
                parents[nxt] = current
                queue.append(nxt)
    return None
