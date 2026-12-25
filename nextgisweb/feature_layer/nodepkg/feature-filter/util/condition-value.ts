import type { FeatureLayerFieldDatatype } from "@nextgisweb/feature-layer/type/api";

import type { FilterCondition, Operator, ResolvedFieldRef } from "../type";

function isNullOperator(
  operator: Operator
): operator is "is_null" | "!is_null" {
  return operator === "is_null" || operator === "!is_null";
}

export function isListOperator(operator: Operator): operator is "in" | "!in" {
  return operator === "in" || operator === "!in";
}

export function isIlikeOperator(operator: Operator) {
  return operator === "ilike" || operator === "!ilike";
}

export function hasConditionValue(
  value: FilterCondition["value"]
): value is NonNullable<FilterCondition["value"]> {
  if (Array.isArray(value)) {
    return value.length > 0;
  }
  return value !== undefined && value !== null && value !== "";
}

export function getValueForOperator(
  field: ResolvedFieldRef | undefined,
  condition: FilterCondition,
  operator: Operator
): FilterCondition["value"] {
  const { value } = condition;
  const canKeepValue = !isNullOperator(operator) && hasConditionValue(value);
  if (!field || !canKeepValue) {
    return undefined;
  }

  const leavingPatternSearch =
    isIlikeOperator(condition.operator) && !isIlikeOperator(operator);
  if (field.lookupTable && leavingPatternSearch) {
    return undefined;
  }

  if (isListOperator(operator)) {
    if (Array.isArray(value)) {
      return value;
    }
    const isNonBlankString = typeof value === "string" && value.trim() !== "";
    if (typeof value === "number" || isNonBlankString) {
      return [value];
    }
    return undefined;
  }

  return Array.isArray(value) ? value[0] : value;
}

function parseNumber(datatype: "INTEGER" | "REAL", value: string) {
  const number = Number(value);
  const valid =
    datatype === "INTEGER"
      ? Number.isSafeInteger(number)
      : Number.isFinite(number);
  return valid ? number : undefined;
}

export function coerceLookupValue(
  datatype: FeatureLayerFieldDatatype,
  value: string | number
): string | number {
  const expectsNumber = datatype === "INTEGER" || datatype === "REAL";
  if (!expectsNumber || typeof value !== "string") {
    return value;
  }

  const number = parseNumber(datatype, value);
  const preservesKey = number !== undefined && String(number) === value;
  return preservesKey ? number : value;
}

export function coerceTagValues(
  datatype: FeatureLayerFieldDatatype,
  values: string[]
): Array<string | number> {
  if (datatype === "STRING") return values;
  if (datatype === "BIGINT") {
    return values
      .filter((v) => /^[+-]?\d+$/.test(v.trim()))
      .map((v) => BigInt(v).toString());
  }
  if (datatype === "INTEGER" || datatype === "REAL") {
    return values
      .map((v) => parseNumber(datatype, v))
      .filter((v) => v !== undefined);
  }
  return [];
}
