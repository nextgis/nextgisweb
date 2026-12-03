import { getUid } from "ol/util";

import { isAbortError } from "@nextgisweb/gui/error/util";
import {
  imageQueue,
  tileLoadFunction,
  transparentImage,
} from "@nextgisweb/pyramid/util";
import type { ImageLayerOptions } from "@nextgisweb/webmap/layer-adapter";
import { renderStyleParams } from "@nextgisweb/webmap/utils/renderRequest";

import Image from "./layer/Image";
import type { LayerOptions } from "./layer/OlLayerAdapter";

interface OlImageLayerOptions extends ImageLayerOptions, LayerOptions {
  hmux?: boolean;
}

export function createImageLayer({
  name,
  source,
  hmux,
  ...options
}: OlImageLayerOptions) {
  return new Image(name, options, {
    url: source.url,
    projection: source.projection,
    ratio: 1,
    crossOrigin: "anonymous",
    imageLoadFunction(imageTile, src) {
      const params = new URL(src, location.href).searchParams;
      const url = new URL(
        source.url
          .replace("{bbox}", params.get("BBOX") ?? "")
          .replace("{width}", params.get("WIDTH") ?? "")
          .replace("{height}", params.get("HEIGHT") ?? ""),
        location.href
      );
      renderStyleParams(
        url.searchParams.get("resource") || null,
        { filter: params.get("filter"), symbols: params.get("symbols") },
        url.searchParams
      );
      const img = imageTile.getImage() as HTMLImageElement;
      const id = getUid(this);

      // Use a timeout to prevent the queue from aborting right after adding,
      // especially in cases with zoomToExtent.
      setTimeout(() => {
        imageQueue.add(
          ({ signal }) =>
            tileLoadFunction({
              src: url.href,
              hmux,
              cache: "no-cache",
              signal,
              sentryMetricOptions: {
                component: COMP_ID,
                baseUrl: location.origin,
              },
            })
              .then((imageUrl) => {
                img.src = imageUrl;
              })
              .catch((error) => {
                if (!isAbortError(error)) {
                  console.error(error);
                }
                img.src = transparentImage;
              }),
          { id }
        );
      });
    },
  });
}
