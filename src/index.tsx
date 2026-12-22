import {
  ButtonItem,
  SliderField,
  Dropdown,
  Field,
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

const getDevices = callable<[], Device[]>("getDevices");
const getColor = callable<[device_id?: number, color_index?: number], Color>("getColor");
const paint = callable<[color: Color, device_id?: number, color_index?: number[]], void>("paint");
const getProfiles = callable<[], string[]>("getProfiles");
const saveProfile = callable<[name: string], boolean>("saveProfile");
const loadProfile = callable<[name: string], boolean>("loadProfile");
const deleteProfile = callable<[name: string], boolean>("deleteProfile");
const cache: { devices: Device[], keys: Keys[] } = { devices: [], keys: [] };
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
  const k = (n) => (n +h /60) % 6;
  const f = (n) => v -v *s *Math.max(Math.min(k(n), 4 -k(n), 1), 0);
  const hex = (x) => Math.round(x *255).toString(16).padStart(2, "0");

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
    { "label": "Entire Zone", "data": -1 },
    ...(cache.keys[device.id].zone < 0
      ? device.leds
      : device.zones.find(zone => zone.id == cache.keys[device.id].zone)?.leds ?? []
    ).map((led) => ({
      "label": led.name,
      "data": led.id
    }))
  ];
  const [color, setColor] = useState<Color>({ hue: 0, saturation: 100, value: 100 });
  const loadColor = async () => {
    let idx = 0;
    const keys = cache.keys[device.id]

    if (keys.led >= 0) idx = device.leds[keys.led].id;
    else if (keys.zone >= 0) idx = device.zones[keys.zone].start;

    const color = await getColor(device.id, idx);

    setColor(color);
  };
  const updateColor = async () => {
    let indices = [];
    const keys = cache.keys[device.id];

    if (keys.led >= 0) indices.push(device.leds[keys.led].id);
    else if (keys.zone >= 0) device.zones[keys.zone].leds.forEach((led) => indices.push(led.id));
    else device.leds.forEach((led) => indices.push(led.id));

    paint(color, device.id, indices);
  }

  useEffect(() => { loadColor() }, []);

  return (
    <PanelSection title={device.name}>
      <PanelSectionRow>
        <div style={{
          display: "flex",
          flexDirection: "column",
          width: "100%",
          gap: "6px" }}>
          <Dropdown
            rgOptions={zoneOptions}
            selectedOption={cache.keys[device.id].zone}
            onChange={(o) => {
              cache.keys[device.id] = { ...cache.keys[device.id], zone: o.data, led: -1 };
              loadColor();
            }} />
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
        <SliderField
          label="Hue"
          value={Math.round(color.hue)}
          min={0}
          max={359}
          step={1}
          onChange={(hue) => {
            setColor({ ...color, hue: hue });
            updateColor();
          }} />
      </PanelSectionRow>
    </PanelSection>
  );
};

function Content() {
  const [devices, setDevices] = useState<Device[]>(cache.devices)
  useEffect(() => {
    const initDevices = async () => {
      if (!cache.devices.length) {
        const devices = await getDevices();

        cache.devices = devices;
        cache.keys = [...cache.devices.map(() => ({ zone: -1, led: -1 }))];

        setDevices(devices);
      }
    };

    initDevices();
  }, []);

  return (
    <>
    {devices.map((device) => (
      <DevicePanel key={device.id} device={device} />
    ))}

    <PanelSection>
      <PanelSectionRow>
        <ButtonItem
          layout="below"
          onClick={() => { call<[boolean], void>("celebrate", true).catch(console.error); }} >Celebrate!</ButtonItem>
      </PanelSectionRow>
      <PanelSectionRow>
        <ButtonItem
          layout="below"
          onClick={(e) => { listProfiles(e, "save"); }} >Save Profile</ButtonItem>
        <ButtonItem
          layout="below"
          onClick={(e) => { listProfiles(e, "load"); }} >Load Profile</ButtonItem>
        <ButtonItem
          layout="below"
          onClick={(e) => { listProfiles(e, "delete"); }} >Delete Profile</ButtonItem>
      </PanelSectionRow>
    </PanelSection>
    </>
  );
};

export default definePlugin(() => {
  console.log("Template plugin initializing, this is called once on frontend startup")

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
      download?.unregister();
      notification?.unregister();
    },
  };
});
