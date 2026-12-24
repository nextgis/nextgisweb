import { useEffect, useMemo, useState } from "react";

import type { Display } from "@nextgisweb/webmap/display";
import type {
  PhotoLayerStore,
  PhotoTransform,
} from "@nextgisweb/webmap/photo/PhotoLayerStore";
import { usePhotoTransform } from "@nextgisweb/webmap/photo/hook/usePhotoTransform";

import type { PhotoGeometries } from "./usePhotoGeometries";

export function usePhotoExtentFilter(
  store: PhotoLayerStore,
  map: Display["map"],
  geometries: PhotoGeometries | undefined
) {
  const [extent, setExtent] = useState(() => map.getExtent());
  const enabled = !!geometries;

  useEffect(() => {
    if (!enabled) return;
    const updateExtent = () => setExtent(map.getExtent());
    updateExtent();
    return map.adapter.subscribeMoveEnd(updateExtent);
  }, [map, enabled]);

  const transform = useMemo<PhotoTransform | undefined>(() => {
    if (!geometries) return undefined;
    const ids = new Set<number>();
    for (const [id, geometry] of geometries) {
      if (geometry.intersectsExtent(extent)) ids.add(id);
    }
    return (features) => features.filter((feature) => ids.has(feature.id));
  }, [extent, geometries]);
  usePhotoTransform(store, "extent", transform);
}
