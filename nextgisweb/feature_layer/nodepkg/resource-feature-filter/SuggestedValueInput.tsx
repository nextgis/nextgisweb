import { useEffect, useState } from "react";
import type { CSSProperties } from "react";

import { AutoComplete, Select } from "@nextgisweb/gui/antd";

import type { DefaultFilterValueInputProps } from "../feature-filter/component/DefaultFilterValueInput";
import { useUniqueValue } from "../hook/useUniqueValue";

interface SuggestedValueInputProps extends DefaultFilterValueInputProps {
  style: CSSProperties;
  keyname: string;
  isMultiple: boolean;
  resourceId: number;
}

export function UniqueValueInput({
  value,
  keyname,
  resourceId,
  isMultiple,
  ...rest
}: SuggestedValueInputProps) {
  const [search, setSearch] = useState("");

  useEffect(() => {
    setSearch("");
  }, [keyname, resourceId]);

  const { options, isLoading } = useUniqueValue({
    resourceId,
    keyname,
    search,
    startLoading: true,
  });

  const filterOption = (
    input: string,
    option?: { label?: unknown; value?: unknown }
  ) =>
    String(option?.label ?? option?.value ?? "")
      .toLowerCase()
      .includes(input.toLowerCase());

  const onSearch = (nextSearch: string) => {
    setSearch(nextSearch);
  };

  if (isMultiple) {
    return (
      <Select
        mode="tags"
        value={Array.isArray(value) ? value.map(String) : []}
        options={options}
        loading={isLoading}
        showSearch={{ filterOption, onSearch }}
        {...rest}
      />
    );
  }

  return (
    <AutoComplete
      value={value !== null ? String(value) : undefined}
      options={options}
      showSearch={{ filterOption, onSearch }}
      {...rest}
    />
  );
}
