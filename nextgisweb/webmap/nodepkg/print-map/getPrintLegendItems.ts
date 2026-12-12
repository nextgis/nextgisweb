import type { LegendTreeNode } from "@nextgisweb/webmap/type/api";

import type { TreeStore } from "../store/tree-store/TreeStore";
import { getLegendSymbolRender } from "../utils/symbolsIntervals";

export function getPrintLegendItems(treeStore: TreeStore): LegendTreeNode[] {
  const visibleIds = new Set(treeStore.visibleInRangeIds);

  const collect = (
    parent: number | { childrenIds: number[] }
  ): LegendTreeNode[] =>
    treeStore
      .getChildren(parent)
      .reverse()
      .flatMap((item): LegendTreeNode[] => {
        if (item.isGroup()) {
          const children = collect(item.id);
          return children.length
            ? [
                {
                  title: item.title,
                  is_group: true,
                  is_legend: false,
                  children,
                },
              ]
            : [];
        }

        if (!item.isLayer() || !visibleIds.has(item.id)) return [];
        const { has_legend, symbols } = item.legendInfo;
        if (!has_legend || !symbols?.length) return [];

        const render = getLegendSymbolRender(item.symbols);
        const visibleSymbols = symbols.filter(
          (symbol) => render(symbol) !== false
        );
        if (!visibleSymbols.length) return [];

        const node: LegendTreeNode = {
          title: item.title,
          is_group: false,
          is_legend: false,
          children: [],
        };

        if (symbols.length === 1) {
          node.icon = visibleSymbols[0].icon.data;
        } else {
          node.children = visibleSymbols.map((symbol) => ({
            title: symbol.display_name,
            is_group: false,
            is_legend: true,
            icon: symbol.icon.data,
            children: [],
          }));
        }
        return [node];
      });

  return collect(treeStore);
}
