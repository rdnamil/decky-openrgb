import time
from typing import Iterable
from engine import  Frame,Layer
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

EFFECTS = { "Rainbow": Rainbow() }
