import {
  ButtonItem,
  Menu,
  MenuItem,
  PanelSection,
  PanelSectionRow,
  Field,
  ToggleField,
  SliderField,
  Dropdown,
  ConfirmModal,
  gamepadSliderClasses,
  showModal,
  showContextMenu
} from "@decky/ui";
import {
  callable,
  definePlugin,
  toaster,
  // routerHook
} from "@decky/api"
import { useState, useEffect } from "react";
import { FaLightbulb } from "react-icons/fa";
import { TextInputModal } from "./CustomModals";

interface Device {
  id: number;
  name: string;
  color: Color;
  zones: Zone[];
  leds: Led[];
  keys: Keys;
}

interface Zone {
  id: number;
  name: string;
  color: Color;
  leds: Led[];
}

interface Led {
  id: number;
  name: string;
  color: Color;
}

interface Color {
  h: number;
  s: number;
  b: number;
}

interface Keys {
  zone: number;
  led: number;
}

const getEnabled = callable<[], boolean>("getEnabled");
const toggle = callable<[state: boolean], void>("toggle");
const getDevices = callable<[], Device[]>("getDevices");
const getProfiles = callable<[], string[]>("getProfiles");
const saveProfile = callable<[name: string], boolean>("saveProfile");
const loadProfile = callable<[name: string], boolean>("loadProfile");
const deleteProfile = callable<[name: string], boolean>("deleteProfile");
const showListMenu = (
  anchor: EventTarget | Window,
  title: string, items: string[],
  onSubmit: (item: string) => void,
  extra?: { label: string; onSelected: () => void }
) => {
  showContextMenu(
    <Menu label={title} cancelText="Cancel">
      {extra && <MenuItem onSelected={extra.onSelected}>{extra.label}</MenuItem>}
      {items.map((item) => (
        <MenuItem key={item} onSelected={() => onSubmit(item)}>{item}</MenuItem>
      ))}
      {!extra && items.length == 0 && <MenuItem disabled>No profiles found</MenuItem>}
    </Menu>,
    anchor
  );
};
const notify = (body: string, critical = false, timeout = 300) => {
  setTimeout(() => toaster.toast({ title: "Decky-OpenRGB", body, icon: <FaLightbulb/>, critical }), timeout);
}
const cache: { enabled: boolean; devices: Device[] } = { enabled: false, devices: [] };

function hsvToHex(h: number, s: number, v: number) {
  s /= 100;
  v /= 100;
  const k = (n) => (n +h /60) % 6;
  const f = (n) => v -v *s *Math.max(Math.min(k(n), 4 -k(n), 1), 0);
  const hex = (x) => Math.round(x *255).toString(16).padStart(2, "0");

  return `#${hex(f(5))}${hex(f(3))}${hex(f(1))}`;
}

function DevicePanel({ device, refreshSignal }: { device: Device, refreshSignal: number }) {
  const [keys, setKeys] = useState<Keys>(device.keys);
  const zoneOptions = [{ "label": "Entire Device", "data": -1 }, ...device.zones.map(z => ({ "label": z.name, "data": z.id }))];
  const ledOptions = [{ "label": keys.zone < 0? "Entire Device" : "Entire Zone", "data": -1 },
    ...(keys.zone < 0
      ? device.leds
      : device.zones.find(z => keys.zone == z.id)?.leds ?? []
    ).map(l => ({ "label": l.name, "data": l.id }))];

  const setDeviceKeys = callable<[device_id: number, zone: number, led: number], void>("setDeviceKeys");
  const updateDeviceKeys = async ({ zone, led }: { zone: number, led: number }) => {
    try {
      await setDeviceKeys(device.id, zone, led);
    } catch (error) {
      console.error("Failed to update device keys: ", error);
    }
  };

  const getColor = (k: Keys) => {
    if (k.led >= 0) return device.leds.find(l => keys.led == l.id)?.color ?? device.color;

    if (k.zone >= 0) return device.zones.find(z => keys.zone == z.id)?.color ?? device.color;

    return device.color;
  }
  const [color, setColor] = useState<Color>(() => getColor(device.keys));

  useEffect(() => {
    setKeys(device.keys);
    setColor(getColor(device.keys));
  }, [refreshSignal]);

  const setDeviceColor = callable<[device_id: number, h: number, s: number, b: number], void>("setDeviceColor");
  const setZoneColor = callable<[device_id: number, zone_id: number, h: number, s: number, b:number], void>("setZoneColor");
  const setLedColor = callable<[device_id: number, zone_id: number, h: number, s: number, b:number], void>("setLedColor");

  const updateColor = async (color: Color) => {
    try {
      if (keys.led >= 0) await setLedColor(device.id, keys.led, color.h, color.s, color.b);
      else if (keys.zone >= 0) await setZoneColor(device.id, keys.zone, color.h, color.s, color.b);
      else await setDeviceColor(device.id, color.h, color.s, color.b);
    } catch (error) {
      console.error("Failed to update device color: ", error);
    }
  };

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

  return (
    <PanelSection title={device.name}>
      <PanelSectionRow>
        <div style={{
          display: "flex",
          flexDirection: "column",
          width: "100%",
          gap: "6px" }}>

          <div style={{ fontSize: "12px", fontWeight: 600 }}>Zone</div>
          <Dropdown
          rgOptions={zoneOptions}
          selectedOption={keys.zone}
          onChange={(o) => {
            const next = { ...keys, zone: o.data, led: -1 };
            setKeys(next);
            updateDeviceKeys(next);
          }} />

          <div style={{ fontSize: "12px", fontWeight: 600 }}>LED</div>
          <Dropdown
          rgOptions={ledOptions}
          selectedOption={keys.led}
          onChange={(o) => {
            const next = { ...keys, led: o.data };
            setKeys(next);
            updateDeviceKeys(next);
          }} />
        </div>
      </PanelSectionRow>
      <PanelSectionRow>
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
      </PanelSectionRow>
      <PanelSectionRow>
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
              updateColor(next);
            }}
            showValue
            valueSuffix="°"
            bottomSeparator="none" />
        </div>
      </PanelSectionRow>
      <PanelSectionRow>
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
              updateColor(next);
            }}
            showValue
            valueSuffix="%"
            bottomSeparator="none" />
        </div>
      </PanelSectionRow>
      <PanelSectionRow>
        <div className="OpenRGB_BrightnessSlider">
          <SliderField
            label="Brightness"
            value={Math.round(color.b)}
            min={0}
            max={100}
            step={1}
            onChange={(value) => {
              const next = { ...color, b: value };
              setColor(next);
              updateColor(next);
            }}
            showValue
            valueSuffix="%" />
        </div>
      </PanelSectionRow>
    </PanelSection>
  );
}

function Content() {
  const [refreshSignal, setRefreshSignal] = useState(0);
  const [devices, setDevices] = useState<Device[]>(cache.devices);
  const refreshDevices = async () => {
    try {
      const result = await getDevices();
      setDevices(result);
    } catch (error) {
      console.error("Failed to get devices: ", error);
    }
  }

  const [enabled, setEnabled] = useState(cache.enabled);

  useEffect(() => {
    const loadEnabled = async () => {
      try {
        const result = await getEnabled();
        setEnabled(result);
      } catch (error) {
        console.error("Failed to get toggle state: ", error);
      }
    };

    loadEnabled();
  }, []);

  const onEnabledChanged = async (state: boolean) => {
    setEnabled(state);

    try {
      await toggle(state);
      await refreshDevices();
      setRefreshSignal(prev => prev +1);
    } catch (error) {
      console.error("Failed to toggle OpenRGB: ", error);
      setEnabled(!state);
    }
  }

  const saveAs = async (name: string) => {
    try {
      const success = await saveProfile(name);

      if (success) notify(`Saved profile "${name}"`);
    } catch (error) {
      console.error("Failed to save profile: ", error);
      notify(`Couldn't save profile "${name}"`);
    }
  };
  const listProfiles = async (e: MouseEvent | GamepadEvent, mode: "save" | "load" | "delete") => {
    const anchor = e.currentTarget ?? window;

    try {
      const profiles = await getProfiles();
      const handleProfileSelected = async (name: string) => {
        try {
          if (mode == "save") {
            await saveAs(name);
          } else if (mode == "load") {
            const success = await loadProfile(name);

            if (success) {
              notify(`Loaded profile "${name}"`);
              await refreshDevices();
              setRefreshSignal(prev => prev +1);
            }
          } else {
            showModal(
              <ConfirmModal
                strTitle="Delete profile"
                strDescription={`Delete ${name}?`}
                strOKButtonText="Delete"
                bDestructiveWarning
                onOK={async () => {
                  try {
                    const success = await deleteProfile(name);

                    if (success) notify(`Deleted profile "${name}"`);
                  } catch (error) {
                    console.error(`Failed to ${mode} profile: `, error);
                    notify(`Couldn't ${mode} profile "${name}"`);
                  }
                }} />
            );
          }
        } catch (error) {
          console.error(`Failed to ${mode} profile: `, error);
          notify(`Couldn't ${mode} profile "${name}"`);
        }
      }

      showListMenu(
        anchor,
        "Select profile",
        profiles,
        handleProfileSelected,
        mode == "save"
        ? { label: "New profile...", onSelected: () => showModal(
          <TextInputModal title="Save Profile As" onSubmit={saveAs} />
        )}
        : undefined
      );
    } catch (error) {
      console.error("Failed to retreive profiles: ", error);
    }
  };

  useEffect(() => {
    void refreshDevices().then(() => setRefreshSignal(prev => prev +1));
  }, []);

  useEffect(() => { cache.enabled = enabled; }, [enabled]);
  useEffect(() => { cache.devices = devices; }, [devices]);

  return (
    <>
      <PanelSection>
        <PanelSectionRow>
          <ToggleField
            label="Enabled"
            checked={enabled}
            onChange={onEnabledChanged} />
        </PanelSectionRow>
      </PanelSection>

      {enabled && devices.map(device => (
        <DevicePanel key={device.id} device={device} refreshSignal={refreshSignal} />
      ))}

      {enabled && <PanelSection title="Profiles">
        <PanelSectionRow>
          <ButtonItem
            layout="below"
            bottomSeparator="none"
            onClick={(e) => listProfiles(e, "save")} >Save Profile</ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem
            layout="below"
            bottomSeparator="none"
            onClick={(e) => listProfiles(e, "load")} >Load Profile</ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem
            layout="below"
            bottomSeparator="none"
            onClick={(e) => listProfiles(e, "delete")} >Delete Profile</ButtonItem>
        </PanelSectionRow>
      </PanelSection>}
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
