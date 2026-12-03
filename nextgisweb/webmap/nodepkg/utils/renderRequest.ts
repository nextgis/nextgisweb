import { routeURL } from "@nextgisweb/pyramid/api";
import type { LayerSymbols } from "@nextgisweb/webmap/compat/type";

import { NO_LAYER_SYMBOLS } from "./symbolsIntervals";

const storageKey = "ngw.render.refresh";
let renderChangeStamps: Record<string, number>;

try {
  renderChangeStamps = JSON.parse(localStorage.getItem(storageKey) || "{}");
} catch {
  renderChangeStamps = {};
}

export function getRenderChangeStamp(
  styleId: number | string
): number | undefined {
  return renderChangeStamps[styleId];
}

export function refreshRenderCache(styleId: number | string): number {
  const stamp = Date.now();
  renderChangeStamps[styleId] = stamp;
  try {
    localStorage.setItem(storageKey, JSON.stringify(renderChangeStamps));
  } catch {
    // ignore
  }
  return stamp;
}

export interface RenderStyleOptions {
  filter?: string | null;
  symbols?: LayerSymbols | string;
}

export function renderStyleParams(
  styleId: number | string | null,
  { filter, symbols }: RenderStyleOptions,
  params = new URLSearchParams()
): URLSearchParams {
  if (styleId === null) return params;
  if (filter) params.set("filter[" + styleId + "]", filter);
  const value = Array.isArray(symbols) ? symbols.join(",") : symbols;
  if (value && value !== NO_LAYER_SYMBOLS) {
    params.set("symbols[" + styleId + "]", value);
  }
  return params;
}

export function renderImageUrl(styleId: number): string {
  return (
    routeURL("render.image") +
    `?resource=${styleId}&extent={bbox}&size={width},{height}&nd=204`
  );
}

export function renderTileUrl(
  styleId: number,
  {
    nd = 200,
    changeStamp = getRenderChangeStamp(styleId),
    ...style
  }: RenderStyleOptions & { nd?: 200 | 204; changeStamp?: number } = {}
): string {
  const params = new URLSearchParams({
    resource: String(styleId),
    nd: String(nd),
  });
  renderStyleParams(styleId, style, params);
  if (changeStamp) {
    params.set("_refresh", String(changeStamp));
  }
  return routeURL("render.tile") + "?z={z}&x={x}&y={y}&" + params;
}
