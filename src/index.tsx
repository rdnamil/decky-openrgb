import {
  ButtonItem,
  SliderField,
  Dropdown,
  Field,
  ToggleField,
  Menu,
  MenuItem,
  PanelSection,
  PanelSectionRow,
  ConfirmModal,
  showModal,
  showContextMenu
} from "@decky/ui";
import {
  callable,
  definePlugin,
  toaster,
  call
} from "@decky/api";
import { useState, useEffect } from "react";
import { FaLightbulb } from "react-icons/fa";
import { TextInputModal } from "./CustomModals";
import { EffectSettingsPanel } from "./EffectSettings";

interface Led {
  "id": number;
  "name": string;
}

interface Zone {
  "id": number,
  "start": number;
  "name": string;
  "leds": Led[];
}

interface Device {
  "id": number;
  "name": string;
  "zones": Zone[];
  "leds": Led[];
}

interface Keys {
  "zone": number;
  "led": number;
}

interface Color {
  hue: number;
  saturation: number;
  value: number;
}

const getEnabled = callable<[], boolean>("getEnabled");
const getSmartEnabled = callable<[], boolean>("getSmartEnabled");
const getBrightness = callable<[], number>("getBrightness");
const getModes = callable<[], string[]>("getModes");
const getMode = callable<[], string>("getMode");
const getDevices = callable<[], Device[]>("getDevices");
const getColor = callable<[device_id?: number, color_index?: number], Color>("getColor");
const paint = callable<[color: Color, device_id?: number, color_index?: number[]], void>("paint");
const getProfiles = callable<[], string[]>("getProfiles");
const saveProfile = callable<[name: string], boolean>("saveProfile");
const loadProfile = callable<[name: string], boolean>("loadProfile");
const deleteProfile = callable<[name: string], boolean>("deleteProfile");
const cache: {
  enabled: boolean,
  smart: boolean,
  brightness: number,
  modes: string[],
  mode: string,
  devices: Device[],
  keys: Record<number, Keys>
  colors: Record<number, Color>
} = {
  enabled: false,
  smart: false,
  brightness: 0,
  modes: ["Static"],
  mode: "Static",
  devices: [],
  keys: {},
  colors: {}
};
const notify = (body: string, critical = false, timeout = 300) => {
  setTimeout(() => toaster.toast({ title: "Decky-OpenRGB", body, icon: <FaLightbulb/>, critical }), timeout);
};
const saveAs = async (name: string) => {
  try {
    const success = await saveProfile(name);

    if (success) notify(`Saved profile "${name}"`);
  } catch (error) {
    console.error("Failed to save profile: ", error);
    notify(`Couldn't save profile "${name}"`);
  }
};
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
//             await refreshDevices();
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

function hsvToHex(h: number, s: number, v: number) {
  s /= 100;
  v /= 100;
  const k = (n: number) => (n +h /60) % 6;
  const f = (n: number) => v -v *s *Math.max(Math.min(k(n), 4 -k(n), 1), 0);
  const hex = (x: number) => Math.round(x *255).toString(16).padStart(2, "0");

  return `#${hex(f(5))}${hex(f(3))}${hex(f(1))}`;
}

function DevicePanel({ device }: { device: Device }) {
  const zoneOptions = [
    { "label": "Entire Device", "data": -1 },
    ...device.zones.map((zone) => ({
      "label": zone.name,
      "data": zone.id
    }))
  ];
  const ledOptions = [
    {
      "label": cache.keys[device.id].zone < 0
      ? "Entire Device"
      : "Entire Zone",
      "data": -1
    },
    ...(cache.keys[device.id].zone < 0
      ? device.leds
      : device.zones.find(zone => zone.id == cache.keys[device.id].zone)?.leds ?? []
    ).map((led) => ({
      "label": led.name,
      "data": led.id
    }))
  ];
  const [color, setColorState] = useState<Color>(cache.colors[device.id] ?? { hue: 0, saturation: 0, value: 0 });
  const setColor = (next: Color) => {
    cache.colors[device.id] = next;
    setColorState(next);
  };
  const loadColor = async () => {
    let idx = 0;
    const keys = cache.keys[device.id]

    if (keys.led >= 0) idx = device.leds[keys.led].id;
    else if (keys.zone >= 0) idx = device.zones[keys.zone].start;

    const color = await getColor(device.id, idx);
    const cached = cache.colors[device.id]

    setColor(cached && cached == color? cached : color);
  };
  const updateColor = async (color: Color) => {
    let indices = [];
    const keys = cache.keys[device.id];

    if (keys.led >= 0) indices.push(device.leds[keys.led].id);
    else if (keys.zone >= 0) device.zones[keys.zone].leds.forEach((led) => indices.push(led.id));
    else device.leds.forEach((led) => indices.push(led.id));

    paint(color, device.id, indices);
  }

  useEffect(() => { loadColor() }, []);

  const HUE_SLIDER_CSS = `
    .OpenRGB_${device.id}_HueSlider .SliderTrack {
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
    .OpenRGB_${device.id}_SaturationSlider .SliderTrack {
      --left-track-color: #0000;
      --colored-toggles-main-color: #0000;
      background: linear-gradient(
        90deg,
        hsl(${color.hue}, 0%, ${color.value /2}%),
        hsl(${color.hue}, 100%, ${color.value /2}%)
      );
    }
  `;
  const VALUE_SLIDER_CSS = `
    .OpenRGB_${device.id}_ValueSlider .SliderTrack {
      --left-track-color: #0000;
      --colored-toggles-main-color: #0000;
      background: linear-gradient(
        90deg,
        hsl(${color.hue}, ${color.saturation}%, 0%, 0.0),
        hsl(${color.hue}, ${color.saturation}%, 50%, 1.0)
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
          gap: "6px",
          padding: "6px 0px 6px" }} >
          <div style={{ fontSize: "12px", fontWeight: 600 }}>ZONE</div>
          <Dropdown
            rgOptions={zoneOptions}
            selectedOption={cache.keys[device.id].zone}
            onChange={(o) => {
              cache.keys[device.id] = { ...cache.keys[device.id], zone: o.data, led: -1 };
              loadColor();
            }} />
          <div style={{ fontSize: "12px", fontWeight: 600 }}>LED</div>
          <Dropdown
            rgOptions={ledOptions}
            selectedOption={cache.keys[device.id].led}
            onChange={(o) =>  {
              cache.keys[device.id] = { ...cache.keys[device.id], led: o.data };
              loadColor();
            }} />
        </div>
      </PanelSectionRow>
      <PanelSectionRow>
        <Field label="Color">
          <div style={{
            display: "flex",
            alignItems: "center",
            fontFamily: "monospace",
            gap: 8 }}>
            {hsvToHex(color.hue, color.saturation, color.value)}
            <div style={{
              width: 56,
              height: 22,
              borderRadius: 4,
              border: "1px solid rgba(255,255,255,0.35)",
              background: hsvToHex(color.hue, color.saturation, color.value) }}/>
          </div>
        </Field>
      </PanelSectionRow>
      <PanelSectionRow>
        <div className={`OpenRGB_${device.id}_HueSlider`}>
          <style>{HUE_SLIDER_CSS}</style>
          <SliderField
            label="Hue"
            value={Math.round(color.hue)}
            min={0}
            max={359}
            step={1}
            onChange={(hue) => {
              const next = { ...color, hue: hue };
              setColor(next);
              updateColor(next);
            }}
            showValue
            valueSuffix="°" />
          </div>
      </PanelSectionRow>
      <PanelSectionRow>
        <div className={`OpenRGB_${device.id}_SaturationSlider`}>
          <style>{SATURATION_SLIDER_CSS}</style>
          <SliderField
            label="Saturation"
            value={Math.round(color.saturation)}
            min={0}
            max={100}
            step={1}
            onChange={(sat) => {
              const next = { ...color, saturation: sat };
              setColor(next);
              updateColor(next);
            }}
            showValue
            valueSuffix="%" />
          </div>
      </PanelSectionRow>
      <PanelSectionRow>
        <div className={`OpenRGB_${device.id}_ValueSlider`}>
          <style>{VALUE_SLIDER_CSS}</style>
          <SliderField
            label="Value"
            value={Math.round(color.value)}
            min={0}
            max={100}
            step={1}
            onChange={(val) => {
              const next = { ...color, value: val }
              setColor(next);
              updateColor(next);
            }}
            showValue
            valueSuffix="%" />
          </div>
      </PanelSectionRow>
    </PanelSection>
  );
};

function Content() {
  const [enabled, setEnabled] = useState<boolean>(cache.enabled)
  useEffect(() => {
    const loadEnabled = async () => {
      const enabled = await getEnabled();

      cache.enabled = enabled;
      setEnabled(enabled);
    };

    loadEnabled();
  }, []);

  const [smart, setSmart] = useState<boolean>(cache.smart)
  useEffect(() => {
    const loadSmart = async () => {
      const smart = await getSmartEnabled();

      cache.smart = smart;
      setSmart(smart);
    };

    loadSmart();
  }, []);

  const [brightness, setBrightness] = useState<number>(cache.brightness)
  useEffect(() => {
    const loadBrightness = async () => {
      const brightness = await getBrightness();

      cache.brightness = brightness;
      setBrightness(brightness);
    };

    loadBrightness();
  }, []);

  const [modeOptions, setModeOptions] = useState<string[]>(cache.modes);
  useEffect(() => {
    const loadModeOptions = async () => {
      cache.modes = ["Static", ...await getModes()];

      setModeOptions(cache.modes);
    };

    loadModeOptions();
  }, []);

  const [mode, setMode] = useState<string>(cache.mode);
  useEffect(() => {
    const loadMode = async () => {
      const mode = await getMode();

      cache.mode = mode;
      setMode(mode);
    };

    loadMode();
  }, []);

  const [devices, setDevices] = useState<Device[]>(cache.devices)
  useEffect(() => {
    const initDevices = async () => {
      if (!cache.devices.length) {
        const devices = await getDevices();

        cache.devices = devices;
        cache.keys = Object.fromEntries(
          devices.map((device) => [ device.id, { zone: -1, led: -1 }])
        );

        setDevices(devices);
      }
    };
    initDevices();
  }, []);

  useEffect(() => () => {
    call<[], void>("sync").catch(console.error);
  }, []);

  return (
    <>
    <PanelSection title="Global">
      <PanelSectionRow>
        <ToggleField
          label="Enabled"
          checked={enabled}
          onChange={(e) => {
            setEnabled(e);
            cache.enabled = e;
            call<[boolean], void>("setEnabled", e).catch(console.error);
          }} />
      </PanelSectionRow>
      {enabled && devices.length > 0 && (
        <>
        <PanelSectionRow>
          <div style={{
            display: "flex",
            flexDirection: "column",
            width: "100%",
            gap: "6px",
            padding: "6px 0px 6px" }} >
            <div style={{ fontSize: "12px", fontWeight: 600 }}>MODE</div>
            <Dropdown
              rgOptions={modeOptions.map((o) => ({ "label": o, "data": o }))}
              selectedOption={mode}
              onChange={(o) => {
                cache.mode = o.data;
                setMode(o.data);
                call<[string], void>("setMode", o.data).catch(console.error);
              }}/>
          </div>
        </PanelSectionRow>
        <PanelSectionRow>
          <ToggleField
            label="Smart Brightness"
            checked={smart}
            onChange={(e) => {
              setSmart(e);
              cache.smart = e;
              call<[boolean], void>("setSmartEnabled", e).catch(console.error);
            }} />
          </PanelSectionRow>
          <PanelSectionRow>
          <SliderField
            label="Brightness"
            value={brightness}
            min={0}
            max={100}
            step={1}
            onChange={(val) => {
              setBrightness(val);
              cache.brightness = val;
              call<[number], void>("setBrightness", val).catch(console.error);
            }}
            showValue
            valueSuffix="%" />
        </PanelSectionRow>
        </>
      )}
    </PanelSection>

    {enabled && mode != "Static" && (
      <PanelSection title={mode}>
        <EffectSettingsPanel mode={mode} />
      </PanelSection>
    )}

    {enabled && mode == "Static" && devices.map((device) => (
      <DevicePanel key={device.id} device={device} />
    ))}

    {enabled && devices.length > 0 &&
      <PanelSection>
        <PanelSectionRow>
          <ButtonItem
            layout="below"
            onClick={() => {
              const hue = Math.floor(Math.random() *360);
              call<[boolean, Color], void>("celebrate", true, { hue: hue, saturation: 100, value: 100 }).catch(console.error);
            }} >Celebrate!</ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem
            layout="below"
            onClick={(e) => { listProfiles(e, "save"); }} >Save Profile</ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem
            layout="below"
            onClick={(e) => { listProfiles(e, "load"); }} >Load Profile</ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem
            layout="below"
            onClick={(e) => { listProfiles(e, "delete"); }} >Delete Profile</ButtonItem>
        </PanelSectionRow>
      </PanelSection>
    }
    </>
  );
};

export default definePlugin(() => {
  console.log("Decky-OpenRGB plugin initializing");

  let sleeping = false;

  const suspend = SteamClient.User.RegisterForPrepareForSystemSuspendProgress(() => {
    if (sleeping) return;
    sleeping = true;
    call<[boolean], void>("fade", true).catch(console.error);
  });
  const resume = SteamClient.User.RegisterForResumeSuspendedGamesProgress(() => {
    if (!sleeping) return;
    sleeping = false;
    call<[boolean], void>("fade", false).catch(console.error);
  });

  let lastActive = false;
  let lastProgress = -1;

  const download = SteamClient.Downloads.RegisterForDownloadOverview((overview: any) => {
    const active = overview.update_state == "Downloading" &&
    !overview.paused &&
    !overview.update_is_upload;

    const raw = active? (overview.overall_percent_complete ?? 0) /100 : 0;
    const progress = Math.min(Math.max(raw, 0), 1);

    if (active == lastActive && progress == lastProgress) return;
    lastActive = active;
    lastProgress = progress;

    call<[boolean, number], void>("progressBar", active, progress).catch(console.error);
  });

  const notification = SteamClient.Notifications.RegisterForNotifications(() => {
    call<[boolean], void>("celebrate", true).catch(console.error);
  });

  return {
    name: "OpenRGB",
    titleView: <>OpenRGB</>,
    content: <Content />,
    icon: <FaLightbulb />,
    onDismount() {
      console.log("Unloading")
      suspend?.unregister();
      resume?.unregister();
      download?.unregister();
      notification?.unregister();
    },
  };
});
