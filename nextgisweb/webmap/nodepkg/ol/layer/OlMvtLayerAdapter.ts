import { MVT } from "ol/format";
import VectorTileLayer from "ol/layer/VectorTile";
import VectorTileSource from "ol/source/VectorTile";

import type { SpatialGeometryType } from "@nextgisweb/feature-layer/util/geometry-types";
import type {
  LayerLegendOptions,
  MvtLayerOptions,
} from "@nextgisweb/webmap/layer-adapter";
import { isSldStyle } from "@nextgisweb/webmap/layer-adapter/isSldStyle";

import { OlLayerAdapter } from "./OlLayerAdapter";
import type { LayerOptions } from "./OlLayerAdapter";
import { createSldStyle } from "./sldStyle";

export class OlMvtLayerAdapter extends OlLayerAdapter<
  VectorTileSource,
  VectorTileLayer<VectorTileSource>,
  MvtLayerOptions["source"]
> {
  private readonly geometryType?: SpatialGeometryType;

  constructor(options: MvtLayerOptions) {
    super(
      options.name,
      { title: options.title, isTopLayer: options.isTopLayer },
      options.source
    );
    if (options.isBaseLayer) this.isBaseLayer = true;

    const { geometryType, style } = options;
    this.geometryType = geometryType === "NONE" ? undefined : geometryType;
    if (style !== undefined) {
      this.olLayer.setStyle(
        style && isSldStyle(style) ? createSldStyle(style) : style
      );
    }
  }

  protected createSource({ url }: MvtLayerOptions["source"]): VectorTileSource {
    return new VectorTileSource({ format: new MVT(), url });
  }

  protected createLayer(
    options: LayerOptions & { source: VectorTileSource }
  ): VectorTileLayer<VectorTileSource> {
    return new VectorTileLayer(options);
  }

  get getLegend() {
    return this.geometryType ? this.loadLegend : undefined;
  }

  private readonly loadLegend = async (legendOptions: LayerLegendOptions) => {
    const { geometryType } = this;
    if (!geometryType) return [];

    const { createMvtLegend } = await import("./MvtLegend");
    return createMvtLegend(
      this.olLayer,
      geometryType,
      this.title,
      legendOptions
    );
  };
}
