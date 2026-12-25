import time
import math
from pathlib import Path
from typing import Any, Iterable
from engine import  Frame,Layer, STEAM_ACCENT, mix
from openrgb.utils import RGBColor

class Rainbow(Layer):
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

class Marquee(Layer):
    animated = True
    SETTINGS = {
        "speed": lambda speed: min(100, max(1, speed)),
        "colors": lambda colors: (
            [RGBColor.fromHSV(color["hue"], color["saturation"], color["value"]) for color in colors]
            +([RGBColor(0, 0, 0)] if not len(colors) > 1 else [])
        )
    }
    MAX_INTERVAL = 10
    CURVE = 8
    RED = RGBColor(255, 0, 0)
    GREEN = RGBColor(0, 255, 0)
    WHITE = RGBColor(255, 255, 255)

    def __init__(self, speed: int = 30, colors: list[RGBColor] = [RED, GREEN, WHITE], devices: Iterable[int] | None = None):
        super().__init__(devices)
        self.colors = colors +[RGBColor(0, 0, 0)] if not len(colors) > 1 else colors
        self.speed = min(100, max(1, speed))
        self._next_iter = 0.0
        self._iteration = 0

    def set(self, setting: str, value: Any) -> bool:
        result = super().set(setting, value)

        if result and setting == "speed":
            self._next_iter = time.monotonic()

        return result

    def _get_interval(self) -> float:
        t = (self.speed -1) /99
        curve = (1 -math.exp(-self.CURVE *t)) /(1 -math.exp(-self.CURVE))
        return self.MAX_INTERVAL -curve *(self.MAX_INTERVAL -0.1)

    def start(self, now: float) -> None:
        self._next_iter = now

    def render(self, now: float, frame: Frame) -> None:
        if now >= self._next_iter:
            self._next_iter = now +self._get_interval()
            self._iteration += 1

        for device in self._targets(frame):
            frame[device] = [
                self.colors[(self._iteration +i) %len(self.colors)]
                for i in range(len(frame[device]))
            ]

class Chase(Layer):
    animated = True
    SETTINGS = {
        "head_color": lambda color: RGBColor.fromHSV(color["hue"], color["saturation"], color["value"]),
        "tail_color": lambda color: RGBColor.fromHSV(color["hue"], color["saturation"], color["value"]),
        "speed": lambda speed: min(720, max(1, speed)),
        "reverse": bool
    }
    CURVE = 2

    def __init__(
        self,
        head_color: RGBColor = STEAM_ACCENT,
        tail_color: RGBColor = RGBColor(0, 0, 0),
        speed: int = 180,
        reverse: bool = False,
        devices: Iterable[int] | None = None
    ):
        super().__init__(devices)
        self.head_color = head_color
        self.tail_color = tail_color
        self.speed = min(720, max(1, speed))
        self.reverse = reverse
        self._t0 = time.monotonic()

    def render(self, now: float, frame: Frame) -> None:
        offset = (now -self._t0) *(self.speed /360)
        direction = -1 if self.reverse else 1
        norm = 1 -math.exp(-self.CURVE)

        for device in self._targets(frame):
            leds = frame[device]
            l = len(leds)

            rise = min(0.5, max(0.15, 1 /l))
            fall = 1 -rise

            for i in range(l):
                t = (direction *i /l +offset) %1

                if t < fall:
                    ratio = (1 -math.exp(-self.CURVE *t /fall)) /norm
                else:
                    ratio = (1 -t) /rise

                leds[i] = mix(self.head_color, self.tail_color, ratio)

EFFECTS = {
    "Rainbow": Rainbow(),
    "Battery": Battery(),
    "Marquee": Marquee(),
    "Chase": Chase()
}
