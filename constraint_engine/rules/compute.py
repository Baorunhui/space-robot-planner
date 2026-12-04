"""Compute-capacity checks used by the integrated scheduler."""


def within_capacity(demand: int, capacity: int) -> bool:
    return demand <= capacity


def overlap_exceeds(previous: int, current: int, capacity: int) -> bool:
    return previous + current > capacity
