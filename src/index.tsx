import {
  ButtonItem,
  PanelSection,
  PanelSectionRow,
  Field,
  ToggleField,
  SliderField,
  TextField,
  gamepadSliderClasses,
  staticClasses
} from "@decky/ui";
import {
  addEventListener,
  removeEventListener,
  callable,
  definePlugin,
  toaster,
  // routerHook
} from "@decky/api"
import { useState, useEffect, useRef } from "react";
import { FaLightbulb } from "react-icons/fa";

let openRGBQueue: Promise<unknown> = Promise.resolve()

function enqueueOpenRGB<T>(operation: () => Promise<T>): Promise<T> {
  const result = openRGBQueue.then(operation, operation);

  openRGBQueue = result.then(() => undefined, () => undefined);

  return result;
}

interface Device {
  id: number,
  name: string
  color: Color
}

interface Color {
  h: number,
  s: number,
  b: number
}

const toggle = callable<[state: boolean], void>("toggle");
const getDevices = callable<[], Device[]>("getDevices");

function hsvToHex(h: number, s: number, v: number) {
  s /= 100;
  v /= 100;
  const k = (n) => (n +h /60) % 6;
  const f = (n) => v -v *s *Math.max(Math.min(k(n), 4 -k(n), 1), 0);
  const hex = (x) => Math.round(x *255).toString(16).padStart(2, "0");

  return `#${hex(f(5))}${hex(f(3))}${hex(f(1))}`;
}

function DevicePanel({ device }: { device: Device }) {
  const getDeviceColor = callable<[device_id: number], [number, number, number]>("getDeviceColor");
  const [color, setColor] = useState<Color>({ h: 0, s: 100, b: 100 });

  useEffect(() => {
    const loadDeviceColor = async () => {
      try {
        const [h, s, b] = await enqueueOpenRGB(() => getDeviceColor(device.id));
        setColor({ h, s, b });
      } catch (error) {
        console.error("Failed to get device color: ", error);
      }
    };

    loadDeviceColor();
  }, [device.id]);

  const updateTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const pendingColor = useRef<Color | null>(null);
  const sendingColor = useRef(false);

  const flushColor = async () => {
    if (sendingColor.current) return;

    sendingColor.current = true;

    try {
      while (pendingColor.current != null) {
        const next = pendingColor.current;
        pendingColor.current = null;

        await enqueueOpenRGB(() => setDeviceColor(device.id, next.h, next.s, next.b));
      }
    } catch (error) {
      console.error("Failed to update device color: ", error);
    } finally {
      sendingColor.current = false;

      if (pendingColor.current != null) void flushColor();
    }
  };

  const setDeviceColor = callable<[device_id: number, h: number, s: number, b: number], void>("setDeviceColor");
  const update = (next: Color) => {
    pendingColor.current = next;

    if (updateTimer.current != null) {
      clearTimeout(updateTimer.current);
    }

    updateTimer.current = setTimeout(() => {
      updateTimer.current = null;
      void flushColor();
    }, 50);
  };

  useEffect(() => {
    return () => {
      if (updateTimer.current !== null) {
        clearTimeout(updateTimer.current);
      }
    };
  }, []);
  const HUE_SLIDER_CSS = `
.OpenRGB_HueSlider .${gamepadSliderClasses.SliderTrack} {
  --left-track-color: #0000;
  --colored-toggles-main-color: #0000;
  background: linear-gradient(
    90deg,
    hsl(0, 100%, 50%),
    hsl(60, 100%, 50%),
    hsl(120, 100%, 50%),
    hsl(180, 100%, 50%),
    hsl(240, 100%, 50%),
    hsl(300, 100%, 50%),
    hsl(360, 100%, 50%)
  );
}
`;
  const SATURATION_SLIDER_CSS = `
.OpenRGB_SaturationSlider .${gamepadSliderClasses.SliderTrack} {
  --left-track-color: #0000;
  --colored-toggles-main-color: #0000;
  background: linear-gradient(
    90deg,
    hsl(${color.h}, 0%, 50%),
    hsl(${color.h}, 100%, 50%)
  );
}
`;
  const BRIGHTNESS_SLIDER_CSS = `
.OpenRGB_BrightnessSlider .${gamepadSliderClasses.SliderTrack} {
  --left-track-color: #0000;
  --colored-toggles-main-color: #0000;
  background: linear-gradient(
    90deg,
    hsl(0, 0%, 0%),
    hsl(0, 0%, 100%)
  );
}
`;

  return (
    <PanelSection title={device.name}>
      <Field label="Color" bottomSeparator="none">
        <div style={{
          display: "flex",
          alignItems: "center",
          fontFamily: "monospace",
          gap: 8 }}>
          {hsvToHex(color.h, color.s, color.b)}
          <div style={{
            width: 56,
            height: 22,
            borderRadius: 4,
            border: "1px solid rgba(255,255,255,0.35)",
            background: hsvToHex(color.h, color.s, color.b) }}/>
        </div>
      </Field>
      <div className="OpenRGB_HueSlider">
        <style>{HUE_SLIDER_CSS}</style>
        <SliderField
          label="Hue"
          value={Math.round(color.h)}
          min={0}
          max={360}
          step={1}
          onChange={(value) => {
            const next = { ...color, h: value };
            setColor(next);
            update(next);
          }}
          showValue
          valueSuffix="°"
          bottomSeparator="none" />
      </div>
      <div className="OpenRGB_SaturationSlider">
        <style>{SATURATION_SLIDER_CSS}</style>
        <SliderField
          label="Saturation"
          value={Math.round(color.s)}
          min={0}
          max={100}
          step={1}
          onChange={(value) => {
            const next = { ...color, s: value };
            setColor(next);
            update(next);
          }}
          showValue
          valueSuffix="%"
          bottomSeparator="none" />
      </div>
      <div className="OpenRGB_BrightnessSlider">
        <style>{BRIGHTNESS_SLIDER_CSS}</style>
        <SliderField
          label="Brightness"
          value={Math.round(color.b)}
          min={0}
          max={100}
          step={1}
          onChange={(value) => {
            const next = { ...color, b: value };
            setColor(next);
            update(next);
          }}
          showValue
          valueSuffix="%" />
      </div>
    </PanelSection>
  );
}

function Content() {
  const [enabled, setEnabled] = useState(false);
  const [devices, setDevices] = useState<Device[]>([]);

  const onEnabledChanged = async (state: boolean) => {
    setEnabled(state);

    try {
      await enqueueOpenRGB(() => toggle(state));
    } catch (error) {
      console.error("Failed to toggle OpenRGB: ", error);
      setEnabled(!state);
    }
  }

  useEffect(() => {
    const loadDevices = async () => {
      try {
        const result = await enqueueOpenRGB(() => getDevices());
        setDevices(result);
      } catch (error) {
        console.error("Failed to get devices: ", error);
      }
    };

    loadDevices();
  }, []);

  return (
    <>
      <PanelSection>
        <ToggleField
          label="Enabled"
          checked={enabled}
          onChange={onEnabledChanged} />
      </PanelSection>

      {devices.map(device => (
        <DevicePanel key={device.id} device={device} />
      ))}
    </>
  );
};

export default definePlugin(() => {
  console.log("Decky-OpenRGB plugin initializing")

  return {
    name: "OpenRGB",
    titleView: <>OpenRGB</>,
    content: <Content />,
    icon: <FaLightbulb />,
    onDismount() {
      console.log("Unloading")
      // serverApi.routerHook.removeRoute("/decky-plugin-test");
    },
  };
});
