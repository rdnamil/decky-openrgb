import os

# The decky plugin module is located at decky-loader/plugin
# For easy intellisense checkout the decky-loader code repo
# and add the `decky-loader/plugin/imports` path to `python.analysis.extraPaths` in `.vscode/settings.json`
import decky
import colorsys
import asyncio
from settings import SettingsManager
from openrgb import OpenRGBClient
from openrgb.orgb import Device
from openrgb.utils import RGBColor

SERVER_HOST="127.0.0.1"
SERVER_PORT=6742
CLIENT_NAME="Decky-OpenRGB"

_state = SettingsManager(
    name="OpenRGB",
    settings_directory=os.environ["DECKY_PLUGIN_SETTINGS_DIR"]
)

def _save_state(client: OpenRGBClient, enabled: bool) -> bool:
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

    _state.setSetting("devices", devices)
    _state.setSetting("enabled", enabled)

    return enabled

def _load_state(client: OpenRGBClient) -> bool:
    saved_devices = _state.getSetting("devices", [])
    enabled = _state.getSetting("enabled")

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

def _RGBColor(color: dict) -> RGBColor:
    return RGBColor(
        color["r"],
        color["g"],
        color["b"]
    )

def _rgb_to_hsv(color: RGBColor) -> tuple[float, float, float]:
    h, s, v = colorsys.rgb_to_hsv(color.red /255, color.green /255, color.blue /255)
    return h *360, s *100, v *100

def _getDeviceFromId(client: OpenRGBClient, device_id: int) -> Device:
    return next(device for device in client.devices if device.id == device_id)

def _device(device: Device) -> dict:
    return {
        "id": device.id,
        "name": device.name
    }

def _clear(client: OpenRGBClient) -> None:
    client.clear()

class Plugin:
    def _connect(self):
        self.client = OpenRGBClient(SERVER_HOST, SERVER_PORT, CLIENT_NAME)
        for device in self.client.ee_devices:
            device.set_mode('direct')

        self.enabled = _load_state(self.client)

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
        self._connection_task = asyncio.create_task(self.__connection_loop())
        decky.logger.info("OpenRGB plugin started")

    # Function called first during the unload process, utilize this to handle your plugin being stopped, but not
    # completely removed
    async def _unload(self):
        if self.client is not None:
            _save_state(self.client, self.enabled)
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
        if enabled and self.client is not None:
            _state.setSetting("enabled", enabled)
            self.enabled = _load_state(self.client)
        elif self.client is not None:
            self.enabled = _save_state(self.client, enabled)
            _clear(self.client)

    async def getDevices(self) -> list:
        if self.client is not None:
            return list(map(_device, self.client.ee_devices))

        return []

    async def getDeviceColor(self, device_id: int) -> tuple[float, float, float]:
        if self.client is not None:
            device = _getDeviceFromId(self.client, device_id)
            if device is None or not device.colors:
                raise ValueError(f"OpenRGB device {device_id} was not found or has no colors")
            return _rgb_to_hsv(device.colors[0])

        return (0.0, 0.0, 0.0)

    async def setDeviceColor(self, device_id: int, h: float, s: float, b: float) -> None:
        if self.client is not None:
            device = _getDeviceFromId(self.client, device_id)
            if device is None:
                raise ValueError(f"OpenRGB device {device_id} was not found")
            device.set_color(RGBColor.fromHSV(h, s, b), fast=True)
