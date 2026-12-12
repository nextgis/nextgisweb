import { observer } from "mobx-react-lite";
import { Fragment, useEffect } from "react";
import type { ReactNode } from "react";

import type { LegendTreeNode } from "@nextgisweb/webmap/type/api";

import { LegendSymbolIcon } from "../../component/LegendSymbolIcon";
import { getPrintLegendItems } from "../getPrintLegendItems";
import RndComp from "../rnd-comp";
import type { LegendPrintMapProps, RndCoords } from "../type";

function LegendItems({
  items,
  depth = 0,
}: {
  items: LegendTreeNode[];
  depth?: number;
}): ReactNode {
  return items.map((item, index) => (
    <Fragment key={index}>
      <div className="legend-entry" style={{ paddingInlineStart: depth * 12 }}>
        <LegendSymbolIcon data={item.icon} />
        {item.is_group ? <strong>{item.title}</strong> : item.title}
      </div>
      <LegendItems
        items={item.children}
        depth={depth + (item.is_group ? 1 : 0)}
      />
    </Fragment>
  ));
}

export const LegendPrintMap = observer(
  ({ display, legendCoords, printMapStore }: LegendPrintMapProps) => {
    const { treeStore } = display;
    const { visibleLayers } = treeStore;

    useEffect(() => {
      const visibleLayersWithoutSymbols = visibleLayers.filter(
        treeStore.shouldHaveLegendInfo
      );
      if (visibleLayersWithoutSymbols.length) {
        treeStore.updateResourceLegendSymbols(
          visibleLayersWithoutSymbols.map((layer) => layer.styleId)
        );
      }
    }, [treeStore, visibleLayers]);

    const style = { columnCount: legendCoords.legendColumns };

    return (
      <RndComp
        coords={legendCoords}
        onChange={(rndCoords: RndCoords) => {
          const { legendColumns } = legendCoords;

          printMapStore.layout.updateCoordinates("legendCoords", {
            ...rndCoords,
            displayed: true,
            legendColumns,
          });
        }}
        className="legend-rnd"
        displayed
      >
        <div className="legend" style={style}>
          <LegendItems items={getPrintLegendItems(treeStore)} />
        </div>
      </RndComp>
    );
  }
);

LegendPrintMap.displayName = "LegendPrintMap";
