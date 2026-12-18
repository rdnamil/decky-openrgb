import os

# The decky plugin module is located at decky-loader/plugin
# For easy intellisense checkout the decky-loader code repo
# and add the `decky-loader/plugin/imports` path to `python.analysis.extraPaths` in `.vscode/settings.json`
import decky
import colorsys
import asyncio
import time
from settings import SettingsManager
from openrgb import OpenRGBClient
from openrgb.orgb import LED, Device, Zone
from openrgb.utils import RGBColor

SERVER_HOST="127.0.0.1"
SERVER_PORT=6742
CLIENT_NAME="Decky-OpenRGB"

def _get_states(client: OpenRGBClient) -> list[str]:
    profiles_dir = os.path.join(os.environ['DECKY_PLUGIN_SETTINGS_DIR'], "profiles")

    if not os.path.exists(profiles_dir):
        return []

    return sorted(
        file.removesuffix(".json")
        for file in os.listdir(profiles_dir)
        if file.endswith(".json")
        and os.path.isfile(os.path.join(profiles_dir, file))
    )

def _save_state(client: OpenRGBClient, enabled: bool = True, profile: str = "saved_state") -> bool:
    devices = []

    client.update()

    for device in client.devices:
        leds = []

        for led, color in zip(device.leds, device.colors):
            leds.append({
                "name": led.name,
                "color": {
                    "r": color.red,
                    "g": color.green,
                    "b": color.blue
                }
            })

        devices.append({
            "name": device.name,
            "leds": leds
        })

    sub_dir = "profiles" if profile != "saved_state" else ""
    settings_dir = os.path.join(os.environ['DECKY_PLUGIN_SETTINGS_DIR'], sub_dir)
    settings = SettingsManager(name = profile, settings_directory=settings_dir)
    settings.setSetting("devices", devices)
    settings.setSetting("enabled", enabled)

    return enabled

def _load_state(client: OpenRGBClient, profile: str = "saved_state") -> bool:
    sub_dir = "profiles" if profile != "saved_state" else ""
    settings_dir = os.path.join(os.environ['DECKY_PLUGIN_SETTINGS_DIR'], sub_dir)
    settings = SettingsManager(name = profile, settings_directory=settings_dir)
    saved_devices = settings.getSetting("devices", [])
    enabled = settings.getSetting("enabled")

    for saved_device in saved_devices:
        device = next((device for device in client.devices if device.name == saved_device["name"]), None)

        if device is None:
            continue

        mode = device.modes[device.active_mode]
        if mode.brightness is not None and mode.brightness_min is not None and mode.brightness_max is not None:
            mode.brightness = mode.brightness_max
            device.set_mode(mode)

        saved_leds = {
            led["name"]: led["color"]
            for led in saved_device["leds"]
        }

        colors = [
            _RGBColor(saved_leds[led.name])
            if led.name in saved_leds
            else current_color
            for led, current_color in zip(device.leds, device.colors)
        ]

        device.set_colors(colors)

    return enabled or False

def _remove_state(client: OpenRGBClient, profile: str) -> bool:
    profiles_dir = os.path.join(os.environ['DECKY_PLUGIN_SETTINGS_DIR'], "profiles")

    if not profile or profile in (".", ".."):
        return False

    filename = f"{profile}.json"
    filepath = os.path.join(profiles_dir, filename)

    try:
        if not os.path.isfile(filepath):
            return False

        os.remove(filepath)
        return True

    except OSError as error:
        decky.logger.error(f"Failed to delete profile '{profile}: {error}'")
        return False

def _toggle_enabled(client: OpenRGBClient, enabled: bool) -> bool:
    if enabled:
        settings = SettingsManager(name = "saved_state", settings_directory=os.environ["DECKY_PLUGIN_SETTINGS_DIR"])
        settings.setSetting("enabled", enabled)
        return _load_state(client)
    else:
        _enabled = _save_state(client, enabled)
        _clear(client)
        return _enabled

def _RGBColor(color: dict) -> RGBColor:
    return RGBColor(
        color["r"],
        color["g"],
        color["b"]
    )

def _rgb_to_hsv(color: RGBColor) -> dict:
    h, s, b = colorsys.rgb_to_hsv(color.red /255, color.green /255, color.blue /255)
    # return h *360, s *100, v *100
    return { "h": h* 360, "s": s *100, "b": b*100 }

def _getDeviceFromId(client: OpenRGBClient, device_id: int) -> Device:
    return next(device for device in client.devices if device.id == device_id)

def _getZoneFromId(client: OpenRGBClient, device_id: int, zone_id: int) -> Zone:
    return next(zone for zone in _getDeviceFromId(client, device_id).zones if zone.id == zone_id)

def _getLedFromId(client: OpenRGBClient, device_id: int, led_id: int) -> LED:
    return next(led for led in _getDeviceFromId(client, device_id).leds if led.id == led_id)

def _device(device: Device, keys: dict) -> dict:
    return {
        "id": device.id,
        "name": device.name,
        "color": _rgb_to_hsv(device.colors[0]),
        "zones": list(map(_zone, device.zones)),
        "leds": list(map(_led, device.leds)),
        "keys": keys
    }

def _zone(zone: Zone) -> dict:
    return {
        "id": zone.id,
        "name": zone.name,
        "color": _rgb_to_hsv(zone.colors[0]),
        "leds": list(map(_led, zone.leds))
    }

def _led(led: LED) -> dict:
    return {
        "id": led.id,
        "name": led.name,
        "color": _rgb_to_hsv(led.colors[0])
    }

def _key(device: Device, keys: list) -> dict:
    key = next((key for key in keys if key["id"] == device.id), None)
    if key is None:
        return { "id": device.id, "zone": -1, "led": -1 }

    return key

def _clear(client: OpenRGBClient) -> None:
    client.clear()

def _fade(client: OpenRGBClient, out: bool = False, duration: int = 1) -> None:
    devices = []

    for device in client.ee_devices:
        if out:
            device.set_colors([RGBColor(0, 0, 0) for _ in device.leds], fast = True)

        leds = []

        for led in device.leds:
            color = _rgb_to_hsv(led.colors[0])
            leds.append({
                "led": led,
                "h": color["h"],
                "s": color["s"],
                "max": color["b"]
            })

        devices.append({ "device": device, "leds": leds })

    num_steps = 100

    for step in range(num_steps +1):
        for device in devices:
            device["device"].set_colors([
                RGBColor.fromHSV(led["h"], led["s"], led["max"] *(1 -step /num_steps if out else step /num_steps))
                for led in device["leds"]
            ], fast = True)

        time.sleep(duration /num_steps)

class Plugin:
    def _connect(self):
        self.client = OpenRGBClient(SERVER_HOST, SERVER_PORT, CLIENT_NAME)
        for device in self.client.ee_devices:
            device.set_custom_mode()

        self.enabled = _load_state(self.client)
        if self.enabled: _fade(self.client)

        decky.logger.info("Connected to OpenRGB SDK server")

    async def __connection_loop(self):
        while self.client is None:
            try:
                self._connect()
            except Exception as e:
                decky.logger.warning(f"OpenRGB server is unavailble: {e}. Retrying is 5 seconds...")

            await asyncio.sleep(5)

    # Asyncio-compatible long-running code, executed in a task when the plugin is loaded
    async def _main(self):
        self.client = None
        self.keys = []
        self._connection_task = asyncio.create_task(self.__connection_loop())
        decky.logger.info("OpenRGB plugin started")

    # Function called first during the unload process, utilize this to handle your plugin being stopped, but not
    # completely removed
    async def _unload(self):
        if self.client is not None:
            if self.enabled:
                _save_state(self.client, True)
                _fade(self.client, True)
        decky.logger.info("Goodnight World!")
        pass

    # Function called after `_unload` during uninstall, utilize this to clean up processes and other remnants of your
    # plugin that may remain on the system
    async def _uninstall(self):
        decky.logger.info("Goodbye World!")
        pass

    async def getEnabled(self) -> bool:
        if self.client is not None:
            self.client.update()

        return self.enabled

    async def toggle(self, enabled: bool) -> None:
        if self.client is not None:
            self.enabled = _toggle_enabled(self.client, enabled)

    async def getDevices(self) -> list:
        if self.client is not None:
            self.keys = [_key(device, self.keys) for device in self.client.ee_devices]

            return [_device(device, key) for device, key in zip(self.client.ee_devices, self.keys)]

        return []

    async def getDeviceKeys(self, device_id: int) -> dict:
        deviceKeys = next((key for key in self.keys if key["id"] == device_id), None)

        if deviceKeys is None:
            key = { "id": device_id, "zone": -1, "led": -1 }
            self.keys.append(key)
            return key

        return deviceKeys

    async def setDeviceKeys(self, device_id: int, zone_key: int, led_key: int) -> None:
        keys = await self.getDeviceKeys(device_id)

        keys["zone"] = zone_key
        keys["led"] = led_key

    async def setDeviceColor(self, device_id: int, h: float, s: float, b: float) -> None:
        if self.client is not None:
            device = _getDeviceFromId(self.client, device_id)
            if device is None:
                raise ValueError(f"OpenRGB device {device_id} was not found")
            device.set_color(RGBColor.fromHSV(h, s, b), fast = True)

    async def setZoneColor(self, device_id: int, zone_id: int, h: float, s: float, b: float) -> None:
        if self.client is not None:
            zone = _getZoneFromId(self.client, device_id, zone_id)
            if zone is None:
                raise ValueError(f"OpenRGB zone {zone_id} was not found")
            zone.set_color(RGBColor.fromHSV(h, s, b), fast = True)

    async def setLedColor(self, device_id: int, led_id: int, h: float, s: float, b: float) -> None:
        if self.client is not None:
            led = _getLedFromId(self.client, device_id, led_id)
            if led is None:
                raise ValueError(f"OpenRGB zone {led_id} was not found")
            led.set_color(RGBColor.fromHSV(h, s, b), fast = True)

    async def getProfiles(self) -> list[str]:
        if self.client is not None:
            return _get_states(self.client)

        return []

    async def saveProfile(self, name: str) -> bool:
        if self.client is not None:
            return _save_state(self.client, profile = name)

        return False

    async def loadProfile(self, name: str) -> bool:
        if self.client is not None:
            return _load_state(self.client, profile = name)

        return False

    async def deleteProfile(self, name: str) -> bool:
        if self.client is not None:
            return _remove_state(self.client, name)

        return False
