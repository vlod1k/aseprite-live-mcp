"""Deterministic limited palette ramps; artistic choices stay with the agent."""

from .graphics import color


def generate_palette(start: str, end: str, steps: int) -> list[str]:
    if type(steps) is not int or not 2 <= steps <= 256:
        raise ValueError("Palette ramp needs 2..256 steps")
    a, b = color(start), color(end)
    av = [int(a[i : i + 2], 16) for i in (1, 3, 5, 7)]
    bv = [int(b[i : i + 2], 16) for i in (1, 3, 5, 7)]
    return [
        "#"
        + "".join(
            f"{int(x + (y - x) * n / (steps - 1) + 0.5):02x}" for x, y in zip(av, bv, strict=True)
        )
        for n in range(steps)
    ]
