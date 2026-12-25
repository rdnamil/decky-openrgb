import {
  PanelSectionRow,
  SliderField
} from "@decky/ui";

export interface HSV {
  hue: number;
  saturation: number;
  value: number;
}

interface ColorPickerProps {
  id: string;
  label?: string;
  color: HSV;
  onChange: (color: HSV) => void;
}

export const ColorPicker = ({ id, label, color, onChange }: ColorPickerProps) => {
  const update = (patch: Partial<HSV>) => onChange({ ...color, ...patch });

  return (
    <>
    {label && (
      <PanelSectionRow>
        <div style={{ fontSize: "14px", fontWeight: 600, padding: "6px 0px 6px" }}>{label.toUpperCase()}</div>
      </PanelSectionRow>
    )}
    <PanelSectionRow>
      <div className={`OpenRGB_${id}_HueSlider`}>
        <style>{`
          .OpenRGB_${id}_HueSlider .SliderTrack {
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
          label="Hue"
          value={Math.round(color.hue)}
          min={0}
          max={359}
          step={1}
          onChange={(hue) => update({ hue })}
          showValue
          valueSuffix="°"
          bottomSeparator="none" />
      </div>
    </PanelSectionRow>
    <PanelSectionRow>
      <div className={`OpenRGB_${id}_SaturationSlider`}>
        <style>{`
          .OpenRGB_${id}_SaturationSlider .SliderTrack {
            --left-track-color: #0000;
            --colored-toggles-main-color: #0000;
            background: linear-gradient(
              90deg,
              hsl(${color.hue}, 0%, ${color.value /2}%),
              hsl(${color.hue}, 100%, ${color.value /2}%)
            );
          }
        `}</style>
        <SliderField
          label="Saturation"
          value={Math.round(color.saturation)}
          min={0}
          max={100}
          step={1}
          onChange={(saturation) => update({ saturation })}
          showValue
          valueSuffix="%"
          bottomSeparator="none" />
      </div>
    </PanelSectionRow>
    <PanelSectionRow>
      <div className={`OpenRGB_${id}_ValueSlider`}>
        <style>{`
          .OpenRGB_${id}_ValueSlider .SliderTrack {
            --left-track-color: #0000;
            --colored-toggles-main-color: #0000;
            background: linear-gradient(
              90deg,
              hsl(${color.hue}, ${color.saturation}%, 0%, 0.0),
              hsl(${color.hue}, ${color.saturation}%, 50%, 1.0)
            );
          }
        `}</style>
        <SliderField
          label="Value"
          value={Math.round(color.value)}
          min={0}
          max={100}
          step={1}
          onChange={(value) => update({ value })}
          showValue
          valueSuffix="%" />
      </div>
    </PanelSectionRow>
    </>
  );
};
