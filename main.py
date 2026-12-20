from functools import partial
import os
from typing import Any, Callable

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
from openrgb.utils import RGBColor, OpenRGBDisconnected

SERVER_HOST="127.0.0.1"
SERVER_PORT=6742
CLIENT_NAME="Decky-OpenRGB"
RECONNECT_DELAY=5
BLACK = { "h": 0, "s": 0, "b": 0 }
STEAM_BLUE = { "h": 215, "s": 100, "b": 100 }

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

def _merge_into_saved_state(applied_devices: list[dict]) -> None:
    settings = SettingsManager(name = "saved_state", settings_directory=os.environ["DECKY_PLUGIN_SETTINGS_DIR"])
    saved_devices = settings.getSetting("devices", [])

    for applied_device in applied_devices:
        entry = next((saved_device for saved_device in saved_devices if saved_device["name"] == applied_device["name"]), None)

        if entry is None:
            saved_devices.append({ "name": applied_device["name"], "leds": applied_device["leds"] })
            continue

        leds = { led["name"]: led for led in entry["leds"] }
        for led in applied_device["leds"]:
            leds[led["name"]] = led
        entry["leds"] = list(leds.values())

    settings.setSetting("devices", saved_devices)

def _load_state(client: OpenRGBClient, profile: str = "saved_state") -> bool:
    sub_dir = "profiles" if profile != "saved_state" else ""
    settings_dir = os.path.join(os.environ['DECKY_PLUGIN_SETTINGS_DIR'], sub_dir)
    settings = SettingsManager(name = profile, settings_directory=settings_dir)
    saved_devices = settings.getSetting("devices", [])
    enabled = settings.getSetting("enabled")
    applied = []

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

        device.set_colors(colors, fast=True)
        applied.append(saved_device)

    if profile != "saved_state" and applied:
        _merge_into_saved_state(applied)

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
        decky.logger.error(f"Failed to delete profile '{profile}': {error}")
        return False

def _get_state(profile: str = "saved_state") -> dict:
    sub_dir = "profiles" if profile != "saved_state" else ""
    settings_dir = os.path.join(os.environ['DECKY_PLUGIN_SETTINGS_DIR'], sub_dir)
    settings = SettingsManager(name = profile, settings_directory=settings_dir)
    saved_devices = settings.getSetting("devices", [])
    enabled = settings.getSetting("enabled")

    return { "devices": saved_devices, "enabled": enabled }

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

def _getDeviceFromId(client: OpenRGBClient, device_id: int) -> Device | None:
    return next((device for device in client.devices if device.id == device_id), None)

def _getZoneFromId(client: OpenRGBClient, device_id: int, zone_id: int) -> Zone | None:
    device = _getDeviceFromId(client, device_id)
    if device is None:
        return None
    return next((zone for zone in device.zones if zone.id == zone_id), None)

def _getLedFromId(client: OpenRGBClient, device_id: int, led_id: int) -> LED | None:
    device = _getDeviceFromId(client, device_id)
    if device is None:
        return None
    return next((led for led in device.leds if led.id == led_id), None)

def _led_color(led: LED, saved_leds: dict) -> dict:
    saved = saved_leds.get(led.name)
    return _rgb_to_hsv(_RGBColor(saved) if saved else led.colors[0])

def _led(led: LED, saved_leds: dict) -> dict:
    return {
        "id": led.id,
        "name": led.name,
        "color": _led_color(led, saved_leds)
    }

def _get_devices(client: OpenRGBClient, keys: list) -> list:
    saved_devices = { device["name"]: device for device in _get_state()["devices"] }
    devices = []

    for device, key in zip(client.ee_devices, keys):
        saved = saved_devices.get(device.name)
        saved_leds = { led["name"]: led["color"] for led in saved["leds"] } if saved else {}

        leds = [_led(led, saved_leds) for led in device.leds]
        zones = [{
            "id": zone.id,
            "name": zone.name,
            "color": _led_color(zone.leds[0], saved_leds) if zone.leds else leds[0]["color"],
            "leds": [_led(led, saved_leds) for led in zone.leds]
        } for zone in device.zones]

        devices.append({
            "id": device.id,
            "name": device.name,
            "color": leds[0]["color"] if leds else BLACK,
            "zones": zones,
            "leds": leds,
            "keys": key
        })

    return devices

def _key(device: Device, keys: list) -> dict:
    key = next((key for key in keys if key["id"] == device.id), None)
    if key is None:
        return { "id": device.id, "zone": -1, "led": -1 }

    return key

def _clear(client: OpenRGBClient) -> None:
    client.clear()

def _fade(client: OpenRGBClient, out: bool = False, duration: int = 1) -> None:
    if out:
        _save_state(client, True)

    saved_devices = { device["name"]: device for device in _get_state()["devices"] }
    devices = []

    for device in client.ee_devices:
        saved = saved_devices.get(device.name)
        saved_leds = { led["name"]: led["color"] for led in saved["leds"] } if saved else {}

        leds = []

        for led, current in zip(device.leds, device.colors):
            if led.name in saved_leds:
                color = _rgb_to_hsv(_RGBColor(saved_leds[led.name]))
            else:
                color = _rgb_to_hsv(current)

            leds.append({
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

def _lerp(a: RGBColor, b: RGBColor, t: float) -> RGBColor:
    return RGBColor(
        round(a.red +(b.red -a.red) *t),
        round(a.green +(b.green -a.green) *t),
        round(a.blue +(b.blue -a.blue) *t)
    )

def _progress_bar(client: OpenRGBClient, progress: float) -> None:
    progress = max(0.0, min(1.0, progress))
    saved_devices = { device["name"]: device for device in _get_state()["devices"] }

    for device in client.ee_devices:
        saved_device = saved_devices.get(device.name)
        saved_leds = { led["name"]: led["color"] for led in saved_device["leds"] } if saved_device else {}

        base = [
            _RGBColor(saved_leds[led.name]) if led.name in saved_leds else current
            for led, current in zip(device.leds, device.colors)
        ]

        if not base:
            continue

        peak = max(_rgb_to_hsv(color)["b"] for color in base)
        target = RGBColor.fromHSV(STEAM_BLUE["h"], STEAM_BLUE["s"], peak)

        filled = progress *len(base)
        full = int(filled)
        partial = filled -full

        colors = []

        for i, color in enumerate(base):
            if i < full:
                colors.append(target)
            elif i == full:
                colors.append(_lerp(color, target, partial))
            else:
                colors.append(color)

        device.set_colors(colors, fast=True)

def _celebrate(client: OpenRGBClient, start_progress: float) -> None:
    start_progress = max(0.0, min(1.0, start_progress))
    saved_devices = { device["name"]: device for device in _get_state()["devices"] }
    plans = []

    for device in client.ee_devices:
        saved_device = saved_devices.get(device.name)
        saved_leds = { led["name"]: led["color"] for led in saved_device["leds"] } if saved_device else {}

        base = [
            _RGBColor(saved_leds[led.name]) if led.name in saved_leds else current
            for led, current in zip(device.leds, device.colors)
        ]

        if not base:
            continue

        peak = max(_rgb_to_hsv(color)["b"] for color in base)
        if peak <= 0:
            peak = 100

        target = RGBColor.fromHSV(STEAM_BLUE["h"], STEAM_BLUE["s"], peak)
        white = RGBColor.fromHSV(0, 0, peak)

        filled = start_progress *len(base)
        full = int(filled)
        partial = filled -full

        begin = [
            target if i < full
            else _lerp(color, target, partial) if i == full
            else color
            for i, color in enumerate(base)
        ]

        plans.append((device, base, begin, white))

    time_to_fade_to_white = 0.6
    time_to_fade_to_base = 1.4
    steps = 40

    for step in range(1, steps +1):
        t = step /steps

        for device, base, begin, white in plans:
            device.set_colors([_lerp(color, white, t) for color in begin], fast=True)

        time.sleep(time_to_fade_to_white /steps)

    for step in range(1, steps +1):
        t = step /steps

        for device, base, begin, white in plans:
            device.set_colors([_lerp(white, color, t) for color in base], fast=True)

        time.sleep(time_to_fade_to_base /steps)

class Plugin:
    def _create_client(self) -> tuple[OpenRGBClient, bool]:
        client = OpenRGBClient(SERVER_HOST, SERVER_PORT, CLIENT_NAME)

        try:
            for device in client.ee_devices:
                device.set_custom_mode()

            enabled = _load_state(client)
            if enabled:
                _fade(client)
        except Exception:
            try:
                client.disconnect()
            except Exception:
                pass
            raise

        return client, enabled

    async def _connection_loop(self):
        while self.client is None:
            try:
                client, enabled = await asyncio.to_thread(self._create_client)
                self.client = client
                self.enabled = enabled
                decky.logger.info("Connected to OpenRGB SDK server")
                return
            except Exception as e:
                decky.logger.warning(
                    f"OpenRGB server is unavailable: {e}. Retrying in {RECONNECT_DELAY} seconds..."
                )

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
        except Exception:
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

    # Asyncio-compatible long-running code, executed in a task when the plugin is loaded
    async def _main(self):
        self.client = None
        self.enabled = False
        self.dimmed = False
        self.celebrating = False
        self.progress = 0.0
        self.keys = []
        self._reconnect_task = None
        self._start_reconnect()
        decky.logger.info("OpenRGB plugin started")

    # Function called first during the unload process, utilize this to handle your plugin being stopped, but not
    # completely removed
    async def _unload(self):
        if self._reconnect_task is not None:
            self._reconnect_task.cancel()

        client = self.client
        if client is not None:
            if self.enabled:
                def _shutdown():
                    _fade(client, True)

                await self._try("unload", _shutdown)

            self.client = None
            try:
                client.disconnect()
            except Exception:
                pass

        decky.logger.info("Goodnight World!")

    # Function called after `_unload` during uninstall, utilize this to clean up processes and other remnants of your
    # plugin that may remain on the system
    async def _uninstall(self):
        decky.logger.info("Goodbye World!")

    async def getEnabled(self) -> bool:
        client = self.client
        if client is not None:
            await self._try("update", client.update)

        return self.enabled

    async def toggle(self, enabled: bool) -> None:
        client = self.client
        if client is not None:
            self.enabled = await self._try(
                "toggle",
                lambda: _toggle_enabled(client, enabled),
                default = self.enabled
            )

    async def saveState(self) -> None:
        client = self.client
        if client is not None and self.enabled and not self.dimmed:
            await self._try("save state", lambda: _save_state(client, True), default = None)

    async def getDevices(self) -> list:
        client = self.client
        if client is not None:
            self.keys = [_key(device, self.keys) for device in client.ee_devices]

            return await self._try("get devices", lambda: _get_devices(client, self.keys), default = [])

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
        client = self.client
        if client is None:
            return

        def _set():
            device = _getDeviceFromId(client, device_id)
            if device is None:
                raise ValueError(f"OpenRGB device {device_id} was not found")
            device.set_color(RGBColor.fromHSV(h, s, b), fast = True)

        await self._try("set device color", _set, default = None)

    async def setZoneColor(self, device_id: int, zone_id: int, h: float, s: float, b: float) -> None:
        client = self.client
        if client is None:
            return

        def _set():
            zone = _getZoneFromId(client, device_id, zone_id)
            if zone is None:
                raise ValueError(f"OpenRGB zone {zone_id} was not found")
            zone.set_color(RGBColor.fromHSV(h, s, b), fast = True)

        await self._try("set zone color", _set, default = None)

    async def setLedColor(self, device_id: int, led_id: int, h: float, s: float, b: float) -> None:
        client = self.client
        if client is None:
            return

        def _set():
            led = _getLedFromId(client, device_id, led_id)
            if led is None:
                raise ValueError(f"OpenRGB LED {led_id} was not found")
            led.set_color(RGBColor.fromHSV(h, s, b), fast = True)

        await self._try("set led color", _set, default = None)

    async def getProfiles(self) -> list[str]:
        client = self.client
        if client is not None:
            return await self._try("get profiles", lambda: _get_states(client), default = [])

        return []

    async def saveProfile(self, name: str) -> bool:
        client = self.client
        if client is not None:
            return await self._try("save profile", lambda: _save_state(client, profile = name))

        return False

    async def loadProfile(self, name: str) -> bool:
        client = self.client
        if client is not None:
            return await self._try("load profile", lambda: _load_state(client, profile = name))

        return False

    async def deleteProfile(self, name: str) -> bool:
        client = self.client
        if client is not None:
            return await self._try("delete profile", lambda: _remove_state(client, name))

        return False

    async def fade(self, out: bool = False) -> None:
        client = self.client
        if client is not None and self.enabled:
            if out:
                self.dimmed = True

            await self._try(f"fade {'out' if out else 'in'}", lambda: _fade(client, out))

            if not out:
                self.dimmed = False

    async def progressBar(self, active: bool, progress: float) -> None:
        client = self.client
        if client is not None and self.enabled and not self.dimmed and not self.celebrating:
            progress = progress if active else 0
            await self._try("progress", lambda: _progress_bar(client, progress), default = None)
            self.progress = progress

    async def celebrate(self) -> None:
        client = self.client
        if client is not None and self.enabled and not self.dimmed and not self.celebrating:
            self.celebrating = True
            start = self.progress

            try:
                await self._try("celebrating", lambda: _celebrate(client, start), default=None)
            finally:
                self.celebrating = False
                self.progress = 0.0
