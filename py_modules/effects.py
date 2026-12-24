import time
from pathlib import Path
from typing import Iterable
from engine import  Frame,Layer, mix
from openrgb.utils import RGBColor

class Rainbow(Layer):
    z = 10
    animated = True
    SETTINGS = {
        "speed": lambda value: max(0.0, min(360.0, float(value))),
        "forward": bool
    }

    def __init__(self, speed: int = 180, forward: bool = True, devices: Iterable[int] | None = None):
        super().__init__(devices)
        self.speed = speed
        self.forward = forward
        self._t0 = time.monotonic()

    def render(self, now: float, frame: Frame) -> None:
        direction = -1 if self.forward else 1

        for device in self._targets(frame):
            leds = frame[device]

            for i in range(len(leds)):
                leds[i] = RGBColor.fromHSV(
                    ((now -self._t0) *direction *self.speed +24 *i) %360,
                    100,
                    100
                )

class Battery(Layer):
    z = 10
    animated = True
    SETTINGS = {
        "full_color": lambda color: RGBColor.fromHSV(color["hue"], color["saturation"], color["value"]),
        "empty_color": lambda color: RGBColor.fromHSV(color["hue"], color["saturation"], color["value"])
    }
    POWER_SUPPLY = "/sys/class/power_supply"

    def __init__(
        self,
        full_color: RGBColor = RGBColor.fromHSV(120, 100, 100),
        empty_color: RGBColor = RGBColor.fromHSV(0, 100, 100),
        interval: float = 30,
        devices: Iterable[int] | None = None
    ):
        super().__init__(devices)
        self.full_color = full_color
        self.empty_color = empty_color
        self.interval = interval
        self.percentage: float | None = None
        self._next_poll = 0.0

    def start(self, now: float) -> None:
        self._next_poll = now

    def _read(self) -> float | None:
        for supply in sorted(Path(self.POWER_SUPPLY).glob("*")):
            try:
                if (supply/"type").read_text().strip() != "Battery":
                    continue

                scope = supply/"scope"
                if scope.exists() and scope.read_text().strip() == "Device":
                    continue

                return float((supply/"capacity").read_text().strip())
            except (OSError, ValueError):
                continue

        return None

    def render(self, now: float, frame: Frame) -> None:
        if now >= self._next_poll:
            self._next_poll = now +self.interval
            level = self._read()
            if level is not None:
                self.percentage = level

        if self.percentage is None:
            return

        level = max(0.0, min(100.0, self.percentage))
        color = mix(self.empty_color, self.full_color, level /100)

        for device in self._targets(frame):
            frame[device] = [color] *len(frame[device])

EFFECTS = {
    "Rainbow": Rainbow(),
    "Battery": Battery()
}
