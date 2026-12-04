"""Rover drive/arm mutual exclusion and state prerequisites."""


def drive_ready(state: dict) -> bool:
    return state["localized"] and state["arm"] == "stowed" and state["drive"] == "stopped"


def deploy_ready(state: dict) -> bool:
    return state["drive"] == "stopped" and state["arm"] == "stowed"


def stow_ready(state: dict) -> bool:
    return state["arm"] == "deployed" and not state["held_sample"] and not state["payloads_on"]
