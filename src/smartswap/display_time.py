"""How long something takes, in short plain words."""


def duration(seconds: float) -> str:
    """`2h 43m`, `3d 4h` or `12m`. Anything under a minute is `under 1m`."""
    minutes = int(seconds // 60)
    if minutes < 1:
        return "under 1m"
    days, rest = divmod(minutes, 60 * 24)
    hours, mins = divmod(rest, 60)
    if days:
        return f"{days}d {hours}h"
    if hours:
        return f"{hours}h {mins}m"
    return f"{mins}m"
