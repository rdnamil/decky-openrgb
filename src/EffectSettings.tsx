import {
  PanelSectionRow,
  SliderField,
  ToggleField,
  ButtonItem
} from "@decky/ui";
import { callable } from "@decky/api";
import { useState, useEffect, FC } from "react";
import { HSV, ColorPicker } from "./CustomComponents";

type Settings = Record<string, any>;

interface PanelProps {
  values: Settings;
  set: (name: string, value: unknown) => void;
}

const getEffectSettings = callable<[mode: string], Settings>("getModeSettings");
const setEffectSetting = callable<[name: string, value: unknown], boolean>("setModeSetting");
const cache: Record<string, Settings> = {};

const RainbowSettings: FC<PanelProps> = ({ values, set }) => (
  <>
  <PanelSectionRow>
    <SliderField
      label="Speed"
      value={values.speed}
      min={1}
      max={360}
      step={1}
      onChange={(speed) => set("speed", speed)}
      showValue
      valueSuffix="°/s" />
  </PanelSectionRow>
  </>
);

const BatterySettings: FC<PanelProps> = ({ values, set }) => (
  <>
  <PanelSectionRow>
    <ColorPicker
      id="full_color"
      label="Full Color"
      color={values.full_color}
      onChange={(color) => set("full_color", color)} />
  </PanelSectionRow>
  <PanelSectionRow>
    <ColorPicker
      id="empty_color"
      label="Empty Color"
      color={values.empty_color}
      onChange={(color) => set("empty_color", color)} />
  </PanelSectionRow>
  </>
);

const MarqueeSettings: FC<PanelProps> = ({ values, set }) => (
  <>
  <PanelSectionRow>
    <SliderField
      label="Speed"
      value={values.speed}
      min={1}
      max={100}
      step={1}
      onChange={(speed) => set("speed", speed)}
      showValue
      valueSuffix="%" />
  </PanelSectionRow>
  {values.colors.map((color: HSV, idx: number) => (
    <PanelSectionRow>
      <ColorPicker
        id={`color_${idx}`}
        label={`Color ${idx +1}`}
        color={color}
        onChange={(newColor) => set(
          "colors",
          values.colors.map((c: HSV, i: number) => i == idx? newColor : c)
        )} />
    </PanelSectionRow>
  ))}
  <PanelSectionRow>
    <ButtonItem
      layout="below"
      disabled={values.colors.length >= 4}
      onClick={() => set("colors", [...values.colors, { "hue": 0, "saturation": 0, "value": 100 }])} >Add Color</ButtonItem>
  </PanelSectionRow>
  <PanelSectionRow>
    <ButtonItem
      layout="below"
      disabled={values.colors.length <= 1}
      onClick={() => set("colors", values.colors.slice(0, -1))} >Remove Color</ButtonItem>
  </PanelSectionRow>
  </>
);

const ChaseSettings: FC<PanelProps> = ({ values, set }) => (
  <>
  <PanelSectionRow>
    <ToggleField
      label="Reverse"
      checked={values.reverse}
      onChange={(reverse) => set("reverse", reverse)} />
  </PanelSectionRow>
  <PanelSectionRow>
    <SliderField
      label="Speed"
      value={values.speed}
      min={1}
      max={720}
      step={1}
      onChange={(speed) => set("speed", speed)}
      showValue
      valueSuffix="°/s" />
  </PanelSectionRow>
  <PanelSectionRow>
    <ColorPicker
      id="head_color"
      label="Head Color"
      color={values.head_color}
      onChange={(color) => set("head_color", color)} />
  <PanelSectionRow>
  </PanelSectionRow>
    <ColorPicker
      id="tail_color"
      label="Tail Color"
      color={values.tail_color}
      onChange={(color) => set("tail_color", color)} />
  </PanelSectionRow>
  </>
);

const PANELS: Record<string, FC<PanelProps>> = {
  "Rainbow": RainbowSettings,
  "Battery": BatterySettings,
  "Marquee": MarqueeSettings,
  "Chase": ChaseSettings
};

export function EffectSettingsPanel({ mode }: { mode: string}) {
  const [, setVersion] = useState(0);
  const rerender = () => setVersion((v) => v +1);
  useEffect(() => {
      getEffectSettings(mode)
          .then((values) => {
              cache[mode] = values;
              rerender();
          })
          .catch(console.error);

  }, [mode]);

  const Panel = PANELS[mode];
  const values = cache[mode]

  if (!Panel || !values) return null;

  const set = (name: string, value: unknown) => {
      cache[mode] = { ...cache[mode], [name]: value }
      rerender();
      setEffectSetting(name, value).catch(console.error);
  };

  return <Panel values={values} set={set} />
}
