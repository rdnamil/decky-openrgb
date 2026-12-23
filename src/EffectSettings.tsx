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
    <PanelSectionRow>
        <ToggleField
            label="Direction"
            checked={values.forward}
            onChange={(forward) => set("forward", forward)}/>
    </PanelSectionRow>
    </>
);

const PANELS: Record<string, FC<PanelProps>> = {
    "Rainbow": RainbowSettings
};

export function EffectSettingsPanel({ mode }: { mode: string}) {
    const [loaded, setLoaded] = useState<{ mode: string, values: Settings }>();
    useEffect(() => {
        getEffectSettings(mode)
            .then((values) => setLoaded({ mode, values }))
            .catch(console.error);

    }, [mode]);

    const Panel = PANELS[mode];

    if (!Panel || loaded?.mode != mode) return null;

    const set = (name: string, value: unknown) => {
        setLoaded({ mode, values: { ...loaded.values, [name]: value }});
        setEffectSetting(name, value).catch(console.error);
    };

    return <Panel values={loaded.values} set={set} />
}
