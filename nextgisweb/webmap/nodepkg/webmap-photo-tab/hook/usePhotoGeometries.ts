import WKT from "ol/format/WKT";
import type Geometry from "ol/geom/Geometry";
import { useEffect, useState } from "react";

import { onFeatureChange } from "@nextgisweb/feature-layer/feature-changes";
import { route } from "@nextgisweb/pyramid/api";

export type PhotoGeometries = ReadonlyMap<number, Geometry>;

const wkt = new WKT();

async function fetchGeometries(
  layerId: number,
  srs: number,
  signal: AbortSignal
) {
  const features = await route("feature_layer.feature.collection", layerId).get<
    { id: number; geom: string | null }[]
  >({
    query: {
      geom: true,
      geom_format: "wkt",
      fields: [],
      extensions: [],
      srs,
    },
    signal,
  });

  const geometries = new Map<number, Geometry>();
  for (const { id, geom } of features) {
    if (geom) geometries.set(id, wkt.readGeometry(geom));
  }
  return geometries;
}

export function usePhotoGeometries(
  layerId: number,
  srs: number,
  enabled: boolean,
  onError: () => void
) {
  const [geometries, setGeometries] = useState<PhotoGeometries>();
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    setGeometries(undefined);
    return onFeatureChange((id, change) => {
      if (id !== layerId) return;
      if (change.type !== "delete" && change.geometryChanged === false) return;
      setGeometries(undefined);
      setRevision((value) => value + 1);
    });
  }, [layerId, srs]);

  useEffect(() => {
    if (!enabled || geometries) return;
    const controller = new AbortController();
    const { signal } = controller;
    fetchGeometries(layerId, srs, signal)
      .then((result) => {
        if (!signal.aborted) setGeometries(result);
      })
      .catch(() => {
        if (!signal.aborted) onError();
      });
    return () => controller.abort();
  }, [enabled, geometries, layerId, srs, revision, onError]);

  return geometries;
}
