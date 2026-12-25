import os
import decky
import asyncio
import colorsys
import effects
from typing import Any, Awaitable, Callable, Iterable
from settings import SettingsManager
from openrgb import OpenRGBClient
from openrgb.orgb import LED, Device, Zone
from openrgb.utils import OpenRGBDisconnected, RGBColor
from engine import Engine, Frame, Layer

SERVER_HOST = "127.0.0.1"
SERVER_PORT = 6742
CLIENT_NAME = "Decky-OpenRGB"
RECONNECT_DELAY = 5
_FAILED = object()

def _rgb_to_RGBColor(color: dict) -> RGBColor:
    return RGBColor(color["red"], color["green"], color["blue"])

def _RGBColor_to_rgb(color: RGBColor) -> dict:
    return {
        "red": color.red,
        "green": color.green,
        "blue": color.blue
    }

def _RGBColor_to_hsv(color: RGBColor) -> dict:
    h, s, b = colorsys.rgb_to_hsv(color.red /255, color.green /255, color.blue /255)
    # return h *360, s *100, v *100
    return { "hue": h* 360, "saturation": s *100, "value": b*100 }

def _to_json(value: Any) -> Any:
    if isinstance(value, RGBColor):
        return _RGBColor_to_hsv(value)
    if isinstance(value, Iterable):
        return [_to_json(item) for item in value]
    if isinstance(value, dict):
        return { key: _to_json(item) for key, item in value.items() }
    return value

def _get_profile_settings(profile: str) -> SettingsManager:
    profiles_dir = os.path.join(os.environ['DECKY_PLUGIN_SETTINGS_DIR'], "profiles")
    return SettingsManager(name = profile, settings_directory = profiles_dir)

def _get_profiles() -> list[str]:
    profiles_dir = os.path.join(os.environ['DECKY_PLUGIN_SETTINGS_DIR'], "profiles")

    if not os.path.exists(profiles_dir):
        return []

    return sorted(
        file.removesuffix(".json")
        for file in os.listdir(profiles_dir)
        if file.endswith(".json")
        and os.path.isfile(os.path.join(profiles_dir, file))
    )

def _save_profile(devices: list[Device], base: Frame, name: str) -> bool:
    names = { device.id: device.name for device in devices }
    settings = _get_profile_settings(name).setSetting("devices", {
        names[device]: [_RGBColor_to_rgb(color) for color in colors]
        for device, colors in base.items()
        if device in names
    })
    return True

def _read_profile(devices: list[Device], profile: str) -> Frame | None:
    saved = _get_profile_settings(profile).getSetting("devices", None)

    if not isinstance(saved, dict):
        return None

    ids = { device.name: device.id for device in devices }
    return {
        ids[device]: [_rgb_to_RGBColor(color) for color in colors]
        for device, colors in saved.items()
        if device in ids
    }

def _remove_profile(profile: str) -> bool:
    profiles_dir = os.path.join(os.environ['DECKY_PLUGIN_SETTINGS_DIR'], "profiles")

    if not profile or profile in ("."):
        return False

    file_name = f"{profile}.json"
    file_path = os.path.join(profiles_dir, file_name)

    try:
        if not os.path.isfile(file_path):
            return False

        os.remove(file_path)
    except OSError as e:
        decky.logger.error(f"Failed to delete profile '{profile}': {e}")
        return False

    return True

class Plugin:
    def _set_engine(self) -> None:
        client = self.client
        if client is None:
            return

        self.engine.set_devices({ device.id: len(device.leds) for device in client.ee_devices })
        self.engine.set_base({
            device.id: [colors for colors in device.colors]
            for device in client.ee_devices
        })
        self._load_master_base()
        settings = _get_profile_settings(os.path.join("..", "master_base"))
        self._enabled = settings.getSetting("enabled", False)
        self.engine._fade = 1.0 if self._enabled else 0.0
        self.engine._smart_brightness = settings.getSetting("smart_enabled", False)
        self.engine._brightness = settings.getSetting("brightness", 1.0)
        self.engine._brightness
        decky.logger.info(f"Engine devices: {self.engine.sizes}")

    def _create_client(self) -> OpenRGBClient:
        client = OpenRGBClient(SERVER_HOST, SERVER_PORT, CLIENT_NAME)

        try:
            for device in client.ee_devices:
                device.set_custom_mode()
                mode = device.modes[device.active_mode]
                if mode.brightness is not None and mode.brightness_min is not None and mode.brightness_max is not None:
                    mode.brightness = mode.brightness_max
                    device.set_mode(mode)
        except:
            try:
                client.disconnect()
            except:
                pass
            raise

        return client

    async def _connection_loop(self):
        while self.client is None:
            try:
                client = await asyncio.to_thread(self._create_client)
                self.client = client
                decky.logger.info("Connected to OpenRGB SDK server")
                self._set_engine()
                return
            except Exception as e:
                decky.logger.warning(f"OpenRGB server is unavailable: {e}. Retrying in {RECONNECT_DELAY} seconds...")

            await asyncio.sleep(RECONNECT_DELAY)

    def _start_reconnect(self) -> None:
        if self._reconnect_task is not None and not self._reconnect_task.done():
            return

        self._reconnect_task = asyncio.create_task(self._connection_loop())

    def _handle_disconnect(self, dead_client: OpenRGBClient) -> None:
        if self.client is not dead_client:
            return

        self.client = None

        try:
            dead_client.disconnect()
        except:
            pass

        self._start_reconnect()

    async def _try(self, operation: str, fn: Callable[[], Any], default: Any = False) -> Any:
        client = self.client
        if client is None:
            return default

        try:
            return await asyncio.to_thread(fn)
        except OpenRGBDisconnected as e:
            decky.logger.error(f"OpenRGB disconnected during {operation}: {e}. Reconnecting...")
            self._handle_disconnect(client)
            return default
        except Exception as e:
            decky.logger.error(f"OpenRGB operation {operation} failed: {e}")
            return default

    async def _write_frame(self, frame: Frame) -> bool:
        client = self.client
        if client is None:
            return False

        def _write():
            for device in client.ee_devices:
                colors = frame.get(device.id)
                if colors:
                    device.set_colors(colors, fast=True)

        return await self._try("render", _write, default = _FAILED) is not _FAILED

    async def _main(self):
        self._enabled = False

        self.engine = Engine(self._write_frame)
        self.engine.start()

        self.effect: Layer | None = None
        self.mode = "Static"
        self._apply_mode(_get_profile_settings(os.path.join("..", "master_base")).getSetting("mode", "Static"))

        self.client = None
        self._reconnect_task = None
        self._start_reconnect()

        decky.logger.info("Hello World!")

    async def _unload(self):
        if self._reconnect_task is not None:
            self._reconnect_task.cancel()

        client = self.client
        if client is not None:
            try:
                client.disconnect()
            except:
                pass

            self.client = None

        await asyncio.wait_for(self.engine.stop(), 2)
        decky.logger.info("Goodnight World!")
        pass

    async def _uninstall(self):
        decky.logger.info("Goodbye World!")
        pass

    def _save_master_base(self):
        master = os.path.join("..", "master_base")
        client = self.client
        if client is None:
            return

        _save_profile(client.ee_devices, self.engine.export_base(), master)

    def _load_master_base(self):
        master = os.path.join("..", "master_base")
        client = self.client
        if client is None:
            return

        base = _read_profile(client.ee_devices, master)
        if not base:
            return

        self.engine.set_base(base)

    async def paint(self, color: dict, device_id: int = 0, indices: Iterable[int] = [0]):
        client = self.client
        if client is None:
            return

        self.engine.paint(device_id, indices, RGBColor.fromHSV(color["hue"], color["saturation"], color["value"]))

    async def celebrate(self, quick: bool = False, color: dict = { "hue": 0, "saturation": 0, "value": 100 }):
        self.engine.flash(quick, RGBColor.fromHSV(
            color["hue"],
            color["saturation"],
            color["value"]
        ))

    async def fade(self, out: bool = False, duration: float = 1.0):
        if not self._enabled or self.engine is None:
            return

        to = 0.0 if out else 1.0
        self.engine.fade(to, duration)

    async def progressBar(self, active: bool, ratio: float):
        self.engine.set_progress(active, ratio)

    async def getDevices(self) -> list[dict]:
        client = self.client
        if client is None:
            return []

        def _led(led: LED) -> dict:
            return {
                "id": led.id,
                "name": led.name
            }

        return [{
            "id": device.id,
            "name": device.name,
            "zones": [{
                "id": zone.id,
                "start": sum(
                    len(z.leds)
                    for z in device.zones[:zone_index]
                ),
                "name": zone.name,
                "leds": [_led(led) for led in zone.leds]
            } for zone_index, zone in enumerate(device.zones)],
            "leds": [_led(led) for led in device.leds]
        } for device in client.ee_devices]

    async def getColor(self, device_id: int = 0, index: int = 0) -> dict:
        return _RGBColor_to_hsv(self.engine.export_base()[device_id][index])

    async def getProfiles(self) -> list[str]:
        return _get_profiles()

    async def saveProfile(self, name: str) -> bool:
        client = self.client
        if client is None:
            return False

        return _save_profile(client.ee_devices, self.engine.export_base(), name)

    async def loadProfile(self, profile: str) -> bool:
        client = self.client
        if client is None:
            return False

        base = _read_profile(client.ee_devices, profile)
        if not base:
            return False

        self.engine.set_base(base)
        return True

    async def deleteProfile(self, profile: str) -> bool:
        return _remove_profile(profile)

    async def sync(self):
        self._save_master_base()
        settings = _get_profile_settings(os.path.join("..", "master_base"))
        settings.setSetting("enabled", self._enabled)
        settings.setSetting("smart_enabled", self.engine._smart_brightness)
        settings.setSetting("brightness", self.engine._brightness)

    async def getEnabled(self) -> bool:
        return self._enabled

    async def setEnabled(self, enabled: bool = True) -> None:
        engine = self.engine
        if engine is None:
            return

        self._enabled = enabled
        engine.fade(1.0 if enabled else 0.0, 0.1)

    async def getSmartEnabled(self) -> bool:
        engine = self.engine
        if engine is None:
            return False

        return engine._smart_brightness

    async def setSmartEnabled(self, enabled: bool) -> None:
        engine = self.engine
        if engine is None:
            return

        engine.set_smart_brightness(enabled)

    async def getBrightness(self) -> float:
        engine = self.engine
        if engine is None:
            return 0.0

        return engine._brightness *100

    async def setBrightness(self, brightness: int = 100) -> None:
        engine = self.engine
        if engine is None:
            return

        engine.set_brightness(brightness /100)

    async def getModes(self) -> list[str]:
        engine = self.engine
        if engine is None:
            return []

        return list(effects.EFFECTS)

    async def getMode(self) -> str:
        return self.mode

    async def setMode(self, mode: str) -> None:
        self._apply_mode(mode)
        _get_profile_settings(os.path.join("..", "master_base")).setSetting("mode", self.mode)


    def _apply_mode(self, mode: str) -> None:
        self.mode = mode if mode in effects.EFFECTS else "Static"
        effect = effects.EFFECTS.get(mode)

        if self.effect is not None:
            self.engine.remove(self.effect)

        self.effect = effect

        if self.effect is not None:
            saved = _get_profile_settings(os.path.join("..", "master_base")).getSetting("effects", {}).get(self.mode, {})
            for setting, value in saved.items():
                self.effect.set(setting, value)
            self.engine.add(self.effect)

    async def getModeSettings(self, mode: str) -> dict:
        effect = effects.EFFECTS.get(mode)
        if effect is None:
            return {}

        return { name: _to_json(getattr(effect, name)) for name in effect.SETTINGS }

    async def setModeSetting(self, setting: str, value: Any) -> None:
        if self.effect is None or not self.effect.set(setting, value):
            return

        settings = _get_profile_settings(os.path.join("..", "master_base"))
        saved = settings.getSetting("effects", {})
        saved.setdefault(self.mode, {})[setting] = value
        settings.setSetting("effects", saved)
        self.engine.wake()
