import time
from typing import Iterable
from engine import  Frame,Layer
from openrgb.utils import RGBColor

class Rainbow(Layer):
    z = 10
    animated = True

    def __init__(self, speed: int = 180, forward: bool = True, devices: Iterable[int] | None = None):
        super().__init__(devices)
        self.speed = speed
        self.direction = -1 if forward else 1
        self._t0 = time.monotonic()

    def render(self, now: float, frame: Frame) -> None:
        for device in self._targets(frame):
            leds = frame[device]

            for i in range(len(leds)):
                leds[i] = RGBColor.fromHSV(
                    ((now -self._t0) *self.direction *self.speed +24 *i) %360,
                    100,
                    100
                )

EFFECTS = { "Rainbow": Rainbow() }
