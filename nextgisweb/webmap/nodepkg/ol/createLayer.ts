import type { Layer } from "ol/layer";
import type { Source } from "ol/source";

import {
  createGeoTIFFLayerFromSource,
  createGeoTIFFPaletteStyle,
  setGeoTIFFBandStyle,
  setGeoTIFFRGBIntensityStyle,
} from "@nextgisweb/webmap/geotiff-adapter/createGeoTIFFLayer";
import type {
  GeoTIFFLayerOptions,
  RasterLayerAdapter,
} from "@nextgisweb/webmap/layer-adapter";
import type { LayerProperties } from "@nextgisweb/webmap/layer-adapter/CoreLayer";

import { OlLayerAdapter } from "./layer/OlLayerAdapter";

export function createNativeLayerAdapter<TSource extends Source>(
  layer: Layer<TSource>,
  options: Partial<LayerProperties> & { name: string }
): OlLayerAdapter<TSource> & RasterLayerAdapter {
  const adapter = new (class extends OlLayerAdapter<TSource> {
    protected createSource(): TSource {
      return layer.getSource()!;
    }

    protected createLayer(): Layer<TSource> {
      return layer;
    }
  })(options.name, {
    title: options.title,
    isTopLayer: options.isTopLayer,
  });
  if (options.isBaseLayer) adapter.isBaseLayer = true;
  return adapter;
}

export function createGeoTIFFLayerAdapter(options: GeoTIFFLayerOptions) {
  if (!options.raster) return;
  const { dtype, bands } = options.raster;
  const layer = createGeoTIFFLayerFromSource(options.source.url, {
    dtype,
    bands,
  });
  const adapter = createNativeLayerAdapter(layer, options);
  adapter.setRasterStyle = (style) => {
    if (style.mode === "rgb") {
      setGeoTIFFRGBIntensityStyle(layer, bands ?? [], style);
    } else if (style.mode === "band") {
      setGeoTIFFBandStyle(layer, bands ?? [], style.band, style.alpha);
    } else {
      const paletteStyle = createGeoTIFFPaletteStyle(
        bands ?? [],
        true,
        style.alpha
      );
      if (paletteStyle) layer.setStyle(paletteStyle);
    }
  };
  return adapter;
}
