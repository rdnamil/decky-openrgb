import asyncio
import time
from pathlib import Path
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Iterable
from openrgb.utils import RGBColor

BLACK = RGBColor.fromHEX("#000000")
WHITE = RGBColor.fromHEX("#ffffff")
# STEAM_ACCENT = RGBColor.fromHEX("#1a9fff")
STEAM_ACCENT = RGBColor.fromHEX("#004d80")

Frame = dict[int, list[RGBColor]] # devie id, RGBColor/led
WriteFn = Callable[[Frame], Awaitable[bool]]

def clamp(x: float) -> float:
    return max(0.0, min(1.0, x))

def mix(a: RGBColor, b: RGBColor, t: float) -> RGBColor:
    return RGBColor(
        int(a.red +(b.red -a.red) *t),
        int(a.green +(b.green -a.green) *t),
        int(a.blue +(b.blue -a.blue) *t)
    )

def scale(color: RGBColor, k: float) -> RGBColor:
    return RGBColor(
        int(color.red *k),
        int(color.green *k),
        int(color.blue *k)
    )

class Layer:
    z = 10
    animated = False
    SETTINGS: dict[str, Callable[[Any], Any]] = {}

    def __init__(self, devices: Iterable[int] | None = None):
        self.devices = None if devices is None else set(devices)
        self.finished = False

    def start(self, now: float) -> None:
        pass

    def set(self, setting: str, value: Any) -> bool:
        convert = self.SETTINGS.get(setting)
        if convert is None:
            return False
        setattr(self, setting, convert(value))
        return True

    def render(self, now: float, frame: Frame) -> None:
        raise NotImplementedError

    def _targets(self, frame: Frame) -> list[int]:
        return [device for device in frame if self.devices is None or device in self.devices]

class BaseLayer(Layer):
    z = 0

    def __init__(self):
        super().__init__()
        self.colors: Frame = {}

    def set_device(self, device_id: int, colors: Iterable[RGBColor]) -> None:
        self.colors[device_id] = [color for color in colors]

    def paint(self, device_id: int, indices: Iterable[int], color: RGBColor) -> None:
        leds = self.colors.get(device_id)
        if leds is None:
            return
        for i in indices:
            if 0 <= i < len(leds):
                leds[i] = color

    def render(self, now: float, frame: Frame) -> None:
        for device, colors in self.colors.items():
            leds = frame.get(device)
            if leds is None:
                continue
            for i in range(min(len(leds), len(colors))):
                leds[i] = colors[i]

class ProgressLayer(Layer):
    z = 20

    def __init__(self, color: RGBColor = STEAM_ACCENT, devices: Iterable[int] | None = None):
        super().__init__(devices)
        self.color = color
        self.progress = 0.0

    def set(self, progress: float) -> None:
        self.progress = clamp(progress)

    def render(self, now: float, frame: Frame) -> None:
        for device in self._targets(frame):
            leds = frame[device]
            n = len(leds)
            if n == 0:
                continue
            filled = self.progress *n
            full = int(filled)
            partial = filled -full

            for i in range(min(full, n)):
                leds[i] = self.color
            if full < n:
                leds[full] = mix(leds[full], self.color, partial)

class FlashLayer(Layer):
    z = 30
    animated = True

    def __init__(
        self,
        attack: float = 0.6,
        decay: float = 1.4,
        color: RGBColor = RGBColor.fromHEX("#ffffff"),
        devices: Iterable[int] | None = None
    ):
        super().__init__(devices)
        self.attack = attack
        self.decay = decay
        self.color = color
        self._t0 = 0.0

    def start(self, now: float) -> None:
        self._t0 = now

    def render(self, now: float, frame: Frame) -> None:
        t = now -self._t0

        if t >= self.attack +self.decay:
            self.finished = True
            return

        alpha = t /self.attack if t < self.attack else 1 -((t -self.attack) /self.decay)

        for device in self._targets(frame):
            leds = frame[device]
            for i in range(len(leds)):
                leds[i] = mix(leds[i], self.color, alpha)

@dataclass
class _Ramp:
    start: float
    duration: float
    src: float
    dst: float

    def done(self, now: float) -> bool:
        return now >= self.start +self.duration

    def value(self, now: float) -> float:
        if self.duration <= 0 or self.done(now):
            return self.dst

        return self.src +(self.dst -self.src)* ((now -self.start) /self.duration)

class Engine:
    def __init__(self, write: WriteFn, fps: int = 30) -> None:
        self._write = write
        self.fps = fps

        self.sizes: dict[int, int] = {}
        self.base = BaseLayer()
        self._layers: list[Layer] = []
        self._progress: ProgressLayer | None = None

        self._ramp: _Ramp | None = None
        self._brightness = 1.0
        self._fade = 1.0
        self._smart_brightness = False
        self._backlight: float | None = None
        self._next_poll = 0.0

        self._last: Frame = {}
        self._wake = asyncio.Event()
        self._task: asyncio.Task | None = None

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
            self._task = None

    def wake(self) -> None:
        self._wake.set()

    def resync(self) -> None:
        self._last.clear()
        self.wake()

    def set_devices(self, sizes: dict[int, int]) -> None:
        self.sizes = sizes
        self.resync()

    def set_base(self, colors: Frame) -> None:
        for device, leds in colors.items():
            self.base.set_device(device, leds)
        self.wake()

    def export_base(self) -> Frame:
        return { device: colors for device, colors in self.base.colors.items() }

    def paint(self, device_id: int, indices: Iterable[int], color: RGBColor) -> None:
        self.base.paint(device_id, indices, color)
        self.wake()

    def set_brightness(self, brightness: float) -> None:
        self._brightness = clamp(brightness)
        self.wake()

    def add(self, layer: Layer) -> Layer:
        layer.start(time.monotonic())
        self._layers.append(layer)
        self.wake()
        return layer

    def remove(self, layer: Layer) -> None:
        if layer in self._layers:
            self._layers.remove(layer)
            self.wake()

    def flash(self, quick: bool = False, color: RGBColor = WHITE) -> FlashLayer:
        attack, decay = (0.2, 0.5) if quick else (0.6, 1.4)
        return self.add(FlashLayer(attack, decay, color))

    def set_progress(self, active: bool, ratio: float = 0.0) -> None:
        if not active:
            if self._progress is not None:
                self.remove(self._progress)
                self._progress = None
                return

        if self._progress is None or self._progress not in self._layers:
            self._progress = self.add(ProgressLayer())

        self._progress.set(ratio)
        self.wake()

    def fade(self, to: float, duration: float = 1.0) -> None:
        now = time.monotonic()
        self._ramp = _Ramp(now, duration, self._fade_at(now), clamp(to))
        self.wake()

    def set_smart_brightness(self, enabled: bool) -> None:
        self._smart_brightness = enabled
        self.wake()

    def _get_backlight_at(self, now: float) -> float:
        def _read():
            BACKLIGHTS = Path("/sys/class/backlight")

            self._backlight = None

            for backlight in BACKLIGHTS.iterdir():
                if backlight.name == "backlight":
                    continue

                try:
                    current = int((backlight/"brightness").read_text().strip())
                    maximum = int((backlight/"max_brightness").read_text().strip())

                    if maximum > 0:
                        self._backlight = clamp(current /maximum)
                        return

                except (OSError, ValueError):
                    continue

        if not self._smart_brightness:
            return 1.0

        if now >= self._next_poll:
            self._next_poll = now +0.2
            _read()

        if self._backlight is None:
            return 1.0

        return self._backlight

    def _fade_at(self, now: float) -> float:
        if self._ramp is None:
            return self._fade

        value = self._ramp.value(now)
        if self._ramp.done(now):
            self._fade, self._ramp = self._ramp.dst, None

        return value

    async def _flush(self, frame: Frame) -> bool:
        changed = { device: leds for device, leds in frame.items() if self._last.get(device) != leds }

        if not changed:
            return True

        if await self._write(changed):
            self._last.update(changed)
            return True

        self._last.clear()
        return False

    def _compose(self, now: float) -> Frame:
        frame: Frame = { device: [BLACK] *leds for device, leds in self.sizes.items() }

        self.base.render(now, frame)
        for layer in sorted(self._layers, key=lambda layer: layer.z):
            layer.render(now, frame)

        level = self._brightness *self._get_backlight_at(now) *self._fade_at(now)
        if level != 1.0:
            for device, leds in frame.items():
                frame[device] = [scale(color, level) for color in leds]

        return frame

    def _animating(self) -> bool:
        return self._smart_brightness or self._ramp is not None or any(layer.animated and not layer.finished for layer in self._layers)

    async def _run(self) -> None:
        while True:
            await self._wake.wait()
            self._wake.clear()

            while True:
                ok = True

                try:
                    ok = await self._flush(self._compose(time.monotonic()))
                    self._layers = [layer for layer in self._layers if not layer.finished]
                    keep_going = self._animating()
                except Exception:
                    keep_going = False

                if not ok:
                    await asyncio.sleep(0.25)
                    keep_going = keep_going or self._animating()
                    if not keep_going:
                        break
                    continue

                if not keep_going:
                    break

                await asyncio.sleep(1 /self.fps)
