import { Slider, Space } from "@nextgisweb/gui/antd";
import { gettext } from "@nextgisweb/pyramid/i18n";
import type { TargetPosition } from "@nextgisweb/webmap/control-container/ControlContainer";

import { MapControl } from "./MapControl";

import OpacityIcon from "@nextgisweb/icon/material/opacity";

const msgOpacity = gettext("Opacity");

export function OpacityControl({
  value,
  order,
  position,
  onChange,
}: {
  value: number;
  order?: number;
  position?: TargetPosition;
  onChange: (opacity: number) => void;
}) {
  return (
    <MapControl position={position} order={order} margin bar>
      <Space style={{ gap: 6, marginInline: 8 }}>
        <span title={msgOpacity}>
          <OpacityIcon style={{ display: "block", width: 20, height: 20 }} />
        </span>
        <Slider
          style={{ width: 100 }}
          min={0}
          max={100}
          value={value}
          onChange={onChange}
          tooltip={{ open: false }}
          ariaLabelForHandle={msgOpacity}
        />
      </Space>
    </MapControl>
  );
}
