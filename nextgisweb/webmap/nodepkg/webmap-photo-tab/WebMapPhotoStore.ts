import { action, computed, observable, observableRef, runInAction } from "mobx";
import WKT from "ol/format/WKT";
import type Geometry from "ol/geom/Geometry";

import { onFeatureChange } from "@nextgisweb/feature-layer/feature-changes";
import { route } from "@nextgisweb/pyramid/api";
import type { PhotoLayerStore } from "@nextgisweb/webmap/photo/PhotoLayerStore";
import type { PhotoPanelProps } from "@nextgisweb/webmap/photo/PhotoPanel";

export type PhotoPanelHandlers = Pick<PhotoPanelProps, "onFeatureHover">;

const wkt = new WKT();

export class WebMapPhotoStore {
  @observableRef accessor geometries:
    | ReadonlyMap<number, Geometry>
    | undefined = undefined;
  @observableRef private accessor controller = new AbortController();
  private loading?: Promise<void>;

  private readonly handlers = observable.map<string, PhotoPanelHandlers>(
    undefined,
    { deep: false }
  );

  constructor(
    readonly layerStore: PhotoLayerStore,
    private readonly srs: number
  ) {}

  @computed
  get panelHandlers(): PhotoPanelHandlers {
    const result: PhotoPanelHandlers = {};
    for (const handlers of this.handlers.values()) {
      Object.assign(result, handlers);
    }
    return result;
  }

  @action
  registerPanelHandlers(pluginKey: string, handlers: PhotoPanelHandlers) {
    for (const [owner, registered] of this.handlers) {
      for (const prop of Object.keys(handlers)) {
        if (Object.hasOwn(registered, prop)) {
          throw new Error(
            `PhotoPanel prop "${prop}" is already registered by "${owner}", requested by "${pluginKey}"`
          );
        }
      }
    }
    if (this.handlers.has(pluginKey)) {
      throw new Error(`Photo tool "${pluginKey}" is already registered`);
    }

    this.handlers.set(pluginKey, handlers);
    return action(() => {
      if (this.handlers.get(pluginKey) === handlers) {
        this.handlers.delete(pluginKey);
      }
    });
  }

  get signal() {
    return this.controller.signal;
  }

  subscribe() {
    const unsubscribe = onFeatureChange((layerId, change) => {
      if (layerId !== this.layerStore.layerId) return;
      if (change.type !== "delete" && change.geometryChanged === false) return;
      this.invalidateGeometries();
    });

    return () => {
      unsubscribe();
      this.invalidateGeometries();
    };
  }

  @action
  private invalidateGeometries() {
    this.controller.abort();
    this.controller = new AbortController();
    this.geometries = undefined;
    this.loading = undefined;
  }

  loadGeometries() {
    if (this.geometries) return Promise.resolve();
    return (this.loading ??= this.fetchGeometries(this.signal));
  }

  private async fetchGeometries(signal: AbortSignal) {
    try {
      const features = await route(
        "feature_layer.feature.collection",
        this.layerStore.layerId
      ).get<{ id: number; geom: string | null }[]>({
        query: {
          geom: true,
          geom_format: "wkt",
          fields: [],
          extensions: [],
          srs: this.srs,
        },
        signal,
      });
      if (signal.aborted) return;

      const next = new Map<number, Geometry>();
      for (const { id, geom } of features) {
        if (geom) next.set(id, wkt.readGeometry(geom));
      }
      runInAction(() => {
        this.geometries = next;
      });
    } finally {
      if (!signal.aborted) this.loading = undefined;
    }
  }
}
