import { LookupSelect } from "@nextgisweb/lookup-table/component/lookup-select";
import type { LookupValue } from "@nextgisweb/lookup-table/component/lookup-select/LookupSelect";

import { DefaultFilterValueInput } from "../feature-filter/component/DefaultFilterValueInput";
import type { FilterValueWidgetProps } from "../feature-filter/type";
import {
  coerceLookupValue,
  isIlikeOperator,
} from "../feature-filter/util/condition-value";

import { UniqueValueInput } from "./SuggestedValueInput";

interface ResourceValueWidgetProps extends FilterValueWidgetProps {
  resourceId: number;
}

export function ResourceValueWidget({
  resourceId,
  ...props
}: ResourceValueWidgetProps) {
  const { field, operator, value, placeholder } = props;

  if (isIlikeOperator(operator)) {
    return <DefaultFilterValueInput {...props} />;
  }

  const isMultiple = operator === "in" || operator === "!in";

  if (field.lookupTable) {
    const emptyValue = field.datatype === "STRING" ? "" : null;
    const convert = (key: LookupValue) =>
      coerceLookupValue(field.datatype, key);

    return (
      <LookupSelect
        allowClear
        lookupId={field.lookupTable.id}
        placeholder={placeholder}
        style={{ width: "100%" }}
        mode={isMultiple ? "multiple" : undefined}
        {...props}
        value={value === "" ? undefined : (value as LookupValue[])}
        onChange={(next) => {
          if (Array.isArray(next)) {
            props.onChange(next.map(convert));
          } else {
            props.onChange(next === undefined ? emptyValue : convert(next));
          }
        }}
      />
    );
  }

  const supportsSuggestions =
    field.datatype === "STRING" && ["==", "!=", "in", "!in"].includes(operator);

  if (!supportsSuggestions || field.ref.kind !== "field") {
    return <DefaultFilterValueInput {...props} />;
  }

  return (
    <UniqueValueInput
      resourceId={resourceId}
      keyname={field.ref.keyname}
      placeholder={placeholder}
      isMultiple={isMultiple}
      style={{ width: "100%" }}
      {...props}
    />
  );
}
