import type { ReactElement } from "react";

import type { LegendSymbol } from "@nextgisweb/render/type/api";
import type { LayerSymbols } from "@nextgisweb/webmap/compat/type";

export type LayerLegendSymbol = Omit<LegendSymbol, "icon"> & {
  icon: LegendSymbol["icon"] | ReactElement;
};

export interface LayerLegendOptions {
  signal?: AbortSignal;
  iconSize: number;
}

export interface LayerProperties {
  name: string;
  title: string;
  isTopLayer: boolean;
  isBaseLayer: boolean;
}

export interface CoreLayer extends LayerProperties {
  setVisibility(visibility: boolean): void;
  setOpacity(opacity: number): void;
  setSymbols?(symbols: LayerSymbols): void;
  setZIndex(zIndex: number): void;
  getLegend?(
    options: LayerLegendOptions
  ): Promise<readonly LayerLegendSymbol[]>;
  dispose(): void;
  reload(): void;
}
