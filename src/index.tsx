import {
  ButtonItem,
  SliderField,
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

interface Color {
  hue: number;
  saturation: number;
  value: number;
}

const getColor = callable<[device_id?: number, color_index?: number], Color>("getColor");
const getProfiles = callable<[], string[]>("getProfiles");
const saveProfile = callable<[name: string], boolean>("saveProfile");
const loadProfile = callable<[name: string], boolean>("loadProfile");
const deleteProfile = callable<[name: string], boolean>("deleteProfile");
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
//           await saveAs(name);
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

function Content() {
  const [color, setColor] = useState(0);
  useEffect(() => {
    const loadColor = async () => {
      const color = await getColor();
      setColor(color.hue);
    };

    loadColor();
  }, []);

  return (
    <PanelSection>
    <PanelSectionRow>
    <ButtonItem
    layout="below"
    onClick={() => { call<[boolean], void>("celebrate", true).catch(console.error); }} >Celebrate!</ButtonItem>
    </PanelSectionRow>
    <PanelSectionRow>
    <SliderField
    label="Color"
    value={Math.round(color)}
    min={0}
    max={359}
    step={1}
    onChange={(hue) => {
      setColor(hue);
      call<[number], void>("paint", hue).catch(console.error);
    }}/>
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
