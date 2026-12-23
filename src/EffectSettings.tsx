import {
    PanelSectionRow,
    SliderField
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

const PANELS: Record<string, FC<PanelProps>> = {
    "Rainbow": RainbowSettings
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
