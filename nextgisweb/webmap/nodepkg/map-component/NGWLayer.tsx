import { observer } from "mobx-react-lite";
import { useMemo } from "react";
import type { ReactNode } from "react";

import { NGWLayerContext } from "./context/NGWLayerContext";
import { useMapContext } from "./context/useMapContext";
import { useNGWLayer } from "./hook/useNGWLayer";
import type { LayerOptions, LayerType } from "./hook/useNGWLayer";
import { useResourceLegend } from "./hook/useResourceLegend";

export const NGWLayer = observer(function NGWLayer({
  zIndex,
  opacity,
  children,
  layerType,
  resourceId,
  layerOptions,
}: {
  zIndex?: number;
  opacity?: number;
  children?: ReactNode;
  layerType: LayerType;
  resourceId: number;
  layerOptions?: LayerOptions;
}) {
  const { mapStore: adapter } = useMapContext();

  const [layer, control] = useNGWLayer({
    zIndex,
    opacity,
    mapStore: adapter,
    layerType,
    resourceId,
    layerOptions,
  });

  const getLayerLegend = useMemo(() => layer?.getLegend?.bind(layer), [layer]);

  const getResourceLegend = useResourceLegend(
    resourceId,
    Boolean(children && layer && !getLayerLegend)
  );

  const getLegend = getLayerLegend ?? getResourceLegend;
  const symbols = layerOptions?.symbols;
  const context = useMemo(
    () => ({ layer, resourceId, opacity, symbols, getLegend }),
    [layer, resourceId, opacity, symbols, getLegend]
  );

  return (
    <NGWLayerContext value={context}>
      {control}
      {children}
    </NGWLayerContext>
  );
});
