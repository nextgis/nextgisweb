import type { ReactNode } from "react";

import type { FeatureLayerFieldRead } from "@nextgisweb/feature-layer/type/api";
import type { ActionToolbarAction } from "@nextgisweb/gui/action-toolbar";
import type { SizeType } from "@nextgisweb/gui/antd";
import type { CompositeRead } from "@nextgisweb/resource/type/api";

import type { FilterExpressionString } from "../feature-filter/type";
import type { NgwAttributeType } from "../type";

import type { $FID, $VID, FID_ORDER_KEY } from "./constant";
import type { QueryParams } from "./hook/useFeatureTable";

export type FeatureAttrs = Record<string, NgwAttributeType> & {
  [$FID]: number;
  [$VID]?: number;
  __rowIndex?: number;
};

export type SetValue<T> = ((prevValue: T) => T) | T;

export type ColOrder = "asc" | "desc" | null;

export type OrderBy = [key: string | typeof FID_ORDER_KEY, ordering: ColOrder];

export interface FeatureLayerFieldCol extends Pick<
  FeatureLayerFieldRead,
  "id" | "display_name" | "datatype" | "grid_aggregation"
> {
  keyname?: string;
  flex?: string;
  renderValue?: (value: NgwAttributeType) => ReactNode;
}

export type EffectiveWidths = Record<string, number>;

export interface ActionProps {
  id: number;
  size?: SizeType;
  selectedIds?: number[];
}

export interface FeatureGridProps {
  id: number;
  size?: SizeType;
  actions?: ActionToolbarAction<ActionProps>[];
  version?: number;
  readonly?: boolean;
  canCreate?: boolean;
  queryParams?: QueryParams;
  selectedIds?: number[];
  rightActions?: ActionToolbarAction<ActionProps>[];
  editOnNewPage?: boolean;
  cleanSelectedOnFilter?: boolean;
  globalFilterExpression?: FilterExpressionString;
  beforeDelete?: (featureIds: number[]) => void;
  deleteError?: (featureIds: number[]) => void;
  onSelect?: (selected: number[]) => void;
  onDelete?: (featureIds: number[]) => void;
  onSave?: (value: CompositeRead | undefined) => void;
  onOpen?: (opt: { featureId: number; resourceId: number }) => void;
}
