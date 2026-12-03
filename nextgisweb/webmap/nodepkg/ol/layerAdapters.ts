import type { LayerDisplayAdapterCtor } from "../DisplayLayerAdapter";
import { entrypointsLoader } from "../compat/util/entrypointLoader";
import type { LayerAdapters } from "../layer-adapter";

import { createImageLayer } from "./createImageLayer";
import { createGeoTIFFLayerAdapter } from "./createLayer";
import { createURLLayer } from "./createURLLayer";
import { OlGeoJsonLayerAdapter } from "./layer/OlGeoJsonLayerAdapter";
import type { OlLayerAdapter } from "./layer/OlLayerAdapter";
import { OlMvtLayerAdapter } from "./layer/OlMvtLayerAdapter";

export const layerAdapters: LayerAdapters<OlLayerAdapter> = {
  mvt: (options) => new OlMvtLayerAdapter(options),
  image: createImageLayer,
  geotiff: createGeoTIFFLayerAdapter,
  tile: createURLLayer,
  webmap: async (item, options) => {
    const { adapter } = item;
    const Adapter = (await entrypointsLoader([adapter]))[
      adapter
    ] as LayerDisplayAdapterCtor;
    return new Adapter().createLayer(item, options);
  },
  geojson: (options) => new OlGeoJsonLayerAdapter(options),
};
