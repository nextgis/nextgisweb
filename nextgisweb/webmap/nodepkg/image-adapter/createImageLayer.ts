import { renderImageUrl } from "@nextgisweb/webmap/utils/renderRequest";

import type { WebmapLayerOptions } from "../layer-adapter";
import { createImageLayer as createOlImageLayer } from "../ol/createImageLayer";
import type { CreateLayerOptions } from "../type/CreateLayerOptions";

export function createImageLayer(
  item: CreateLayerOptions,
  options?: WebmapLayerOptions
) {
  const name =
    item.id !== undefined
      ? String(item.id)
      : Math.random().toString(36).slice(2);
  return createOlImageLayer({
    name,
    source: { url: renderImageUrl(item.styleId) },
    maxResolution: item.maxResolution ?? undefined,
    minResolution: item.minResolution ?? undefined,
    visible: item.visibility,
    opacity: item.opacity ?? 1.0,
    hmux: options?.hmux,
  });
}
