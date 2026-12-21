import type { ReactNode } from "react";

import type { FeatureLayerFieldDatatype } from "@nextgisweb/feature-layer/type/api";
import { useThemeVariables } from "@nextgisweb/gui/hook";

import TagIcon from "@nextgisweb/icon/material/tag";

import "./FieldLabel.less";

interface FieldLabelProps {
  label: ReactNode;
  datatype?: FeatureLayerFieldDatatype;
  isVirtual?: boolean;
}

export function FieldLabel({ label, datatype, isVirtual }: FieldLabelProps) {
  const themeVariables = useThemeVariables({
    "theme-padding-sm": "paddingSM",
    "theme-color-text-quaternary": "colorTextQuaternary",
    "theme-font-size-sm": "fontSizeSM",
  });

  return (
    <div className="ngw-feature-layer-field-label" style={themeVariables}>
      <span className="label">
        {label}
        {isVirtual && <TagIcon />}
      </span>
      {datatype && <span className="datatype">{datatype}</span>}
    </div>
  );
}
