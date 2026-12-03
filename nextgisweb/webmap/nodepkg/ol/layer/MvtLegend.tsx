import Feature from "ol/Feature";
import {
  LineString,
  MultiLineString,
  MultiPoint,
  MultiPolygon,
  Point,
  Polygon,
} from "ol/geom";
import type { Geometry } from "ol/geom";
import type VectorTileLayer from "ol/layer/VectorTile";
import { toContext } from "ol/render";
import type Style from "ol/style/Style";
import { useEffect, useRef } from "react";

import { getOlGeometryType } from "@nextgisweb/feature-layer/util/geometry-types";
import type { SpatialGeometryType } from "@nextgisweb/feature-layer/util/geometry-types";
import type {
  LayerLegendOptions,
  LayerLegendSymbol,
} from "@nextgisweb/webmap/layer-adapter/CoreLayer";

function createSampleGeometry(geometryType: SpatialGeometryType, size: number) {
  const min = size * 0.2;
  const max = size - min;
  const middle = size / 2;
  const point = [middle, middle];
  const line = [
    [min, middle],
    [max, middle],
  ];
  const ring = [
    [min, min],
    [max, min],
    [max, max],
    [min, max],
    [min, min],
  ];

  switch (getOlGeometryType(geometryType)) {
    case "Point":
      return new Point(point);
    case "MultiPoint":
      return new MultiPoint([point]);
    case "LineString":
      return new LineString(line);
    case "MultiLineString":
      return new MultiLineString([line]);
    case "Polygon":
      return new Polygon([ring]);
    case "MultiPolygon":
      return new MultiPolygon([[ring]]);
  }
}

function MvtLegendIcon({
  feature,
  styles,
  size,
}: {
  feature: Feature;
  styles: readonly Style[];
  size: number;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const context = canvas.current?.getContext("2d");
    if (!context) return;

    const renderer = toContext(context, { size: [size, size] });
    for (const style of styles) {
      renderer.drawFeature(feature, style);
    }
  }, [feature, size, styles]);

  return <canvas ref={canvas} width={size} height={size} />;
}

export function createMvtLegend(
  layer: VectorTileLayer,
  geometryType: SpatialGeometryType,
  title: string,
  { iconSize, signal }: LayerLegendOptions
): readonly LayerLegendSymbol[] {
  if (signal?.aborted) return [];

  const geometry = createSampleGeometry(geometryType, iconSize);
  if (!geometry) return [];

  const feature = new Feature<Geometry>(geometry);
  const resolvedStyles = layer.getStyleFunction()?.(feature, 1);
  if (!resolvedStyles) return [];

  const styles = Array.isArray(resolvedStyles)
    ? resolvedStyles
    : [resolvedStyles];
  if (!styles.length) return [];

  return [
    {
      index: 0,
      parent: null,
      render: null,
      display_name: title,
      icon: <MvtLegendIcon feature={feature} styles={styles} size={iconSize} />,
    },
  ];
}
