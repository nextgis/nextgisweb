import type { Extent } from "@giro3d/giro3d/core/geographic/Extent.js";
import { ElevationLayer } from "@giro3d/giro3d/core/layer/ElevationLayer.js";
import TiledImageSource from "@giro3d/giro3d/sources/TiledImageSource.js";
import XYZ from "ol/source/XYZ";

import { TerrariumFormat } from "./TerrariumFormat";

// Maximum zoom level of terrain tiles (AWS Terrain Tiles provide up to 15)
const TERRAIN_MAX_ZOOM = 15;

export function createTerrainLayer(url: string, extent?: Extent) {
  const source = new XYZ({
    url,
    projection: "EPSG:3857",
    maxZoom: TERRAIN_MAX_ZOOM,
    crossOrigin: "anonymous",
  });
  const tileUrl = source.getTileUrlFunction();
  source.setTileUrlFunction((...args) => {
    const tile = tileUrl(...args);
    return tile ? new URL(tile, location.href).href : undefined;
  });
  return new ElevationLayer({
    extent,
    source: new TiledImageSource({
      source,
      format: new TerrariumFormat(),
    }),
  });
}
