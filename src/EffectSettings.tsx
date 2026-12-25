import {
    PanelSectionRow,
    SliderField,
    ToggleField
} from "@decky/ui";
import { callable } from "@decky/api";
import { useState, useEffect, FC } from "react";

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
        <div className="OpenRGB_HueSlider">
        <style>{`
            .OpenRGB_HueSlider .SliderTrack {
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
        `}</style>
        <SliderField
            label="Full Color"
            value={values.full_color.hue}
            min={0}
            max={359}
            step={1}
            onChange={(hue) => set("full_color", { hue: hue, saturation: 100, value: 100 })}
            showValue
            valueSuffix="°" />
        </div>
    </PanelSectionRow>
    <PanelSectionRow>
        <div className="OpenRGB_HueSlider">
        <SliderField
            label="Empty Color"
            value={values.empty_color.hue}
            min={0}
            max={359}
            step={1}
            onChange={(hue) => set("empty_color", { hue: hue, saturation: 100, value: 100 })}
            showValue
            valueSuffix="°" />
        </div>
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
    </>
);

const SpinnerSettings: FC<PanelProps> = ({ values, set }) => (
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
            max={360}
            step={1}
            onChange={(speed) => set("speed", speed)}
            showValue
            valueSuffix="°/s" />
    </PanelSectionRow>
    </>
);

const PANELS: Record<string, FC<PanelProps>> = {
    "Rainbow": RainbowSettings,
    "Battery": BatterySettings,
    "Marquee": MarqueeSettings,
    "Spinner": SpinnerSettings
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
