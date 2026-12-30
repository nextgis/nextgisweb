/** @registry */
import { pluginRegistry } from "@nextgisweb/jsrealm/plugin";
import type { LayerSupport } from "@nextgisweb/webmap/layer-adapter";
import type { CoreLayer } from "@nextgisweb/webmap/layer-adapter/CoreLayer";
import type { MapStore } from "@nextgisweb/webmap/ol/MapStore";
import type { DisplayConfig } from "@nextgisweb/webmap/type/api";

import type { MapAdapter } from "./type";

export interface MapAdapterPlugin<TLayer extends CoreLayer = CoreLayer> {
  key: string;
  layerSupport: LayerSupport;
  createAdapter: (options: {
    mapStore: MapStore;
  }) => MapAdapter<TLayer> | Promise<MapAdapter<TLayer>>;
  isDefault?: (config: DisplayConfig) => boolean;
  isEnabled?: (config: DisplayConfig) => boolean;
}

export const registry = pluginRegistry<MapAdapterPlugin>(MODULE_NAME);

export function mapAdapterRegistry<TLayer extends CoreLayer>(
  compId: string,
  plugin: MapAdapterPlugin<TLayer>
): MapAdapterPlugin<TLayer> {
  registry.register(compId, plugin);
  return plugin;
}
