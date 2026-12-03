import type { LegendSymbol } from "@nextgisweb/render/type/api";

import type { LayerSymbols } from "../compat/type";

export const NO_LAYER_SYMBOLS = "-1";

type SymbolRender = Pick<LegendSymbol, "index" | "render">;

export function restoreSymbols(intervals: string[]): {
  [symbolIndex: number]: boolean;
} {
  const legendMap: Record<number, boolean> = {};

  if (Array.isArray(intervals)) {
    intervals.forEach((interval) => {
      const [startStr, endStr] = interval.split("-");
      const start = Number(startStr);
      const end = endStr !== undefined ? Number(endStr) : start;

      for (let idx = start; idx <= end; idx++) {
        legendMap[idx] = true;
      }
    });
  }
  return legendMap;
}

function consolidateSymbols(symbols: number[]): string[] {
  const sortedSymbols = symbols.slice().sort((a, b) => a - b);
  const intervals = [];
  let start = sortedSymbols[0];
  let end = start;

  for (let i = 1; i <= sortedSymbols.length; i++) {
    if (sortedSymbols[i] === end + 1) {
      end = sortedSymbols[i];
    } else {
      intervals.push(start === end ? `${start}` : `${start}-${end}`);
      start = sortedSymbols[i];
      end = start;
    }
  }

  return intervals;
}

export function getLegendSymbolRender(selection?: LayerSymbols) {
  let selected: Record<number, boolean> | undefined;
  if (Array.isArray(selection)) {
    selected = restoreSymbols(selection);
  } else if (selection === NO_LAYER_SYMBOLS) {
    selected = {};
  }

  return ({ index, render }: SymbolRender): boolean | null =>
    render === null || !selected ? render : !!selected[index];
}

export function updateLegendSymbolSelection(
  layerSymbols: readonly SymbolRender[],
  itemIntervals: LayerSymbols | undefined,
  symbolIndex: number,
  status: boolean
): Exclude<LayerSymbols, null> {
  const symbols = Array.isArray(itemIntervals)
    ? restoreSymbols(itemIntervals)
    : {};
  symbols[symbolIndex] = status;

  const renderIndexes: number[] = [];
  for (const s of layerSymbols) {
    const render = symbols[s.index] ?? (itemIntervals ? false : s.render);
    if (render) {
      renderIndexes.push(s.index);
    }
  }
  // `-1` - hide layer at all, `null` - use default render without symbols
  const intervals = consolidateSymbols(renderIndexes);
  return intervals.length ? intervals : NO_LAYER_SYMBOLS;
}
