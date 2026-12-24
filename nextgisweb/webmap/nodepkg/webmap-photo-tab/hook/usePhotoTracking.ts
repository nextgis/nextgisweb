import { useCallback, useEffect, useRef } from "react";

import type { Display } from "@nextgisweb/webmap/display";
import type { HighlightEvent } from "@nextgisweb/webmap/highlight-store/HighlightStore";

import type { PhotoGeometries } from "./usePhotoGeometries";

export function usePhotoTracking(
  display: Display,
  layerId: number,
  geometries: PhotoGeometries | undefined
) {
  const highlighted = useRef<HighlightEvent | undefined>(undefined);

  const clearHighlight = useCallback(() => {
    if (!highlighted.current) return;
    display.highlighter.unhighlight((event) => event === highlighted.current);
    highlighted.current = undefined;
  }, [display]);

  useEffect(() => clearHighlight, [clearHighlight, geometries, layerId]);

  const onFeatureHover = useCallback(
    (featureId: number | null) => {
      if (featureId === null) return clearHighlight();
      const geom = geometries?.get(featureId);
      if (!geom) return clearHighlight();
      highlighted.current = { geom, featureId, layerId };
      display.highlighter.highlight(highlighted.current);
      display.map.panToGeom(geom);
    },
    [clearHighlight, display, geometries, layerId]
  );

  return geometries ? onFeatureHover : undefined;
}
