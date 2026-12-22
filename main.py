import os
import decky
import asyncio
from typing import Any, Awaitable, Callable, Iterable
from settings import SettingsManager
from openrgb import OpenRGBClient
from openrgb.orgb import LED, Device, Zone
from openrgb.utils import OpenRGBDisconnected, RGBColor
from engine import Engine, Frame

SERVER_HOST = "127.0.0.1"
SERVER_PORT = 6742
CLIENT_NAME = "Decky-OpenRGB"
RECONNECT_DELAY = 5
_FAILED = object()

def _rgb_to_RGBColor(color: dict) -> RGBColor:
    return RGBColor(color["r"], color["g"], color["b"])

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

def _load_profile(client: OpenRGBClient, engine: Engine, profile: str) -> None:
    profiles_dir = os.path.join(os.environ['DECKY_PLUGIN_SETTINGS_DIR'], "profiles")
    settings = SettingsManager(name = profile, settings_directory = profiles_dir)
    saved_devices = settings.getSetting("devices", [])

    frame = {}

    for saved_device in saved_devices:
        device = next((device for device in client.devices if device.name == saved_device["name"]), None)

        if device is None:
            continue

        saved_leds = {
            led["name"]: led["color"]
            for led in saved_device["leds"]
        }

        frame[device.id] = [
            _rgb_to_RGBColor(saved_leds[led.name])
            if led.name in saved_leds
            else current
            for led, current in zip(device.leds, device.colors)
        ]

    engine.set_base(frame)

class Plugin:
    def _set_engine(self) -> None:
        client = self.client
        if client is None:
            return

        self.engine.set_devices({ device.id: len(device.colors) for device in client.ee_devices })
        self.engine.set_base({ device.id: [RGBColor.fromHEX("#ff0000")] *len(device.colors) for device in client.ee_devices })
        decky.logger.info(f"Engine devices: {self.engine.sizes}")

    def _create_client(self) -> OpenRGBClient:
        client = OpenRGBClient(SERVER_HOST, SERVER_PORT, CLIENT_NAME)

        try:
            for device in client.ee_devices:
                device.set_custom_mode()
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
        self.client = None
        self._reconnect_task = None
        self._start_reconnect()

        self.engine = Engine(self._write_frame)
        self.engine.start()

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

        await self.engine.stop()
        decky.logger.info("Goodnight World!")
        pass

    async def _uninstall(self):
        decky.logger.info("Goodbye World!")
        pass

    async def paint(self, hue: int):
        client = self.client
        if client is None:
            return

        self.engine.paint(0, list(range(len(client.ee_devices[0].colors))), RGBColor.fromHSV(hue, 100, 100))

    async def celebrate(self, quick: bool = False):
        self.engine.flash(quick)

    async def progressBar(self, active: bool, ratio: float):
        self.engine.set_progress(active, ratio)

    async def getProfiles(self) -> list[str]:
        return _get_profiles()

    async def loadProfile(self, name: str):
        client = self.client
        if client is None:
            return

        _load_profile(client, self.engine, name)
