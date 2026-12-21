import type { ReactNode } from "react";

import type { FeatureLayerFieldDatatype } from "@nextgisweb/feature-layer/type/api";
import { Select } from "@nextgisweb/gui/antd";
import type { SelectProps } from "@nextgisweb/gui/antd";

import { FieldLabel } from "./FieldLabel";

export interface FieldSelectOption {
  value: string;
  label: ReactNode;
  datatype?: FeatureLayerFieldDatatype;
  isVirtual?: boolean;
  disabled?: boolean;
}

export type FieldSelectProps = SelectProps<string, FieldSelectOption>;

export function FieldSelect({ options, ...props }: FieldSelectProps) {
  return (
    <Select
      {...props}
      options={options?.map((option) => ({
        ...option,
        label: (
          <FieldLabel
            label={option.label}
            datatype={option.datatype}
            isVirtual={option.isVirtual}
          />
        ),
      }))}
    />
  );
}
