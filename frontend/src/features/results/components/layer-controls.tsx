"use client";

import { Label } from "@/components/ui/label";
import { Slider } from "@/components/ui/slider";
import { Switch } from "@/components/ui/switch";

export interface LayerState {
  parts: boolean;
  damage: boolean;
  /** 0–100 */
  opacity: number;
}

interface LayerControlsProps {
  value: LayerState;
  onChange: (next: LayerState) => void;
  disabled?: boolean;
  disabledReason?: string;
}

export function LayerControls({ value, onChange, disabled, disabledReason }: LayerControlsProps) {
  return (
    <fieldset
      disabled={disabled}
      className="bg-card flex flex-col gap-4 rounded-xl border p-4"
      aria-describedby={disabled && disabledReason ? "layer-controls-reason" : undefined}
    >
      <legend className="sr-only">Overlay layers</legend>
      <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
        <div className="flex items-center gap-2.5">
          <Switch
            id="layer-parts"
            checked={value.parts}
            disabled={disabled}
            onCheckedChange={(parts) => onChange({ ...value, parts })}
          />
          <Label htmlFor="layer-parts" className="flex items-center gap-2 font-normal">
            <span className="bg-mask-part size-2.5 rounded-sm" aria-hidden="true" />
            Vehicle parts
          </Label>
        </div>
        <div className="flex items-center gap-2.5">
          <Switch
            id="layer-damage"
            checked={value.damage}
            disabled={disabled}
            onCheckedChange={(damage) => onChange({ ...value, damage })}
          />
          <Label htmlFor="layer-damage" className="flex items-center gap-2 font-normal">
            <span className="bg-mask-damage size-2.5 rounded-sm" aria-hidden="true" />
            Damage
          </Label>
        </div>
        <div className="flex min-w-48 flex-1 items-center gap-3">
          <span className="text-muted-foreground text-sm" id="opacity-label">
            Opacity
          </span>
          <Slider
            thumbLabel="Overlay opacity"
            aria-labelledby="opacity-label"
            min={0}
            max={100}
            step={5}
            value={[value.opacity]}
            disabled={disabled}
            onValueChange={([opacity]) => onChange({ ...value, opacity: opacity ?? value.opacity })}
          />
          <span className="text-muted-foreground w-10 text-right font-mono text-xs">
            {value.opacity}%
          </span>
        </div>
      </div>
      {disabled && disabledReason ? (
        <p id="layer-controls-reason" className="text-muted-foreground text-xs">
          {disabledReason}
        </p>
      ) : null}
    </fieldset>
  );
}
