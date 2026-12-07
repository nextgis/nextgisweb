import { useState } from "react";
import type { CSSProperties } from "react";

import { AutoComplete } from "@nextgisweb/gui/antd";

import { useUniqueValue } from "../hook/useUniqueValue";

export interface StringAttributeInputProps {
  resourceId: number;
  keyname: string;
  id?: string;
  style?: CSSProperties;
  placeholder?: string;
  disabled?: boolean;
  value?: string | null;
  onChange?: (value: string) => void;
}

export function StringAttributeInput({
  resourceId,
  keyname,
  value,
  ...inputProps
}: StringAttributeInputProps) {
  const [startLoading, setStartLoading] = useState(false);

  const { options } = useUniqueValue({
    resourceId,
    keyname,
    search: value ?? "",
    startLoading,
  });

  return (
    <AutoComplete
      {...inputProps}
      value={value ?? ""}
      allowClear={false}
      options={options}
      onFocus={() => setStartLoading(true)}
      showSearch={{
        filterOption: (input, option) =>
          String(option?.value ?? "")
            .toLowerCase()
            .includes(input.toLowerCase()),
      }}
    />
  );
}
