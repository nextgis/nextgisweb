import type { Extent } from "ol/extent";
import WKT from "ol/format/WKT";
import type Geometry from "ol/geom/Geometry";
import { useEffect, useMemo, useState } from "react";

import { useFeatureLayer } from "@nextgisweb/feature-layer/feature-changes";
import { route } from "@nextgisweb/pyramid/api";
import { useAbortController } from "@nextgisweb/pyramid/hook";
import type { Display } from "@nextgisweb/webmap/display";
import type { PhotoLayerStore } from "@nextgisweb/webmap/photo/PhotoLayerStore";

export type ExtentFilterStatus = "off" | "loading" | "on";

const wkt = new WKT();

interface UseExtentFilterOptions {
  store: PhotoLayerStore;
  display: Display;
  onError: () => void;
}

export function useExtentFilter({
  store,
  display,
  onError,
}: UseExtentFilterOptions) {
  const { layerId } = store;
  const { map } = display;

  const srs = map.displaySrsId;
  const [enabled, setEnabled] = useState(false);
  const [extent, setExtent] = useState<Extent>();
  const [geometries, setGeometries] = useState<Map<number, Geometry>>();

  const { abort, makeSignal } = useAbortController();

  const status: ExtentFilterStatus = enabled
    ? geometries === undefined
      ? "loading"
      : "on"
    : "off";

  const featureIds = useMemo(() => {
    if (!enabled || !extent || !geometries) return undefined;
    const ids = new Set<number>();
    for (const [id, geometry] of geometries) {
      if (geometry.intersectsExtent(extent)) ids.add(id);
    }
    return ids;
  }, [enabled, extent, geometries]);

  const clear = () => {
    if (!geometries) abort();
    setEnabled(false);
    setExtent(undefined);
  };

  useEffect(() => {
    if (!enabled) return;
    return map.adapter.subscribeMoveEnd(() => setExtent(map.getExtent()));
  }, [map, enabled]);

  const loadGeometries = async () => {
    abort();
    const signal = makeSignal();

    try {
      const features = await route(
        "feature_layer.feature.collection",
        layerId
      ).get<{ id: number; geom: string | null }[]>({
        query: {
          geom: true,
          geom_format: "wkt",
          fields: [],
          extensions: [],
          srs,
        },
        signal,
      });
      if (signal.aborted) return;

      const next = new Map<number, Geometry>();
      for (const { id, geom } of features) {
        if (geom) next.set(id, wkt.readGeometry(geom));
      }
      setExtent(map.getExtent());
      setGeometries(next);
    } catch {
      if (!signal.aborted) {
        setGeometries(undefined);
        onError();
        clear();
      }
    }
  };

  useFeatureLayer(layerId, {
    onChange: (change) => {
      if (change.type !== "delete" && change.geometryChanged === false) return;
      if (enabled) {
        loadGeometries();
      } else {
        abort();
        setGeometries(undefined);
      }
    },
  });

  const toggle = () => {
    if (enabled) {
      clear();
    } else {
      setExtent(map.getExtent());
      setEnabled(true);
      if (geometries === undefined) loadGeometries();
    }
  };

  return { status, featureIds, toggle };
}
