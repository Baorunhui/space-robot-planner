"""Sample and onboard-data capacity constraints."""


def sample_fits(used: int, held: int, incoming: int, capacity: int) -> bool:
    return used + held + incoming <= capacity


def data_fits(stored: int, incoming: int, capacity: int) -> bool:
    return stored + incoming <= capacity
