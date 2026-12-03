import { useEffect, useState } from "react";

import { route } from "@nextgisweb/pyramid/api";
import { LoaderCache } from "@nextgisweb/pyramid/util/loader";
import { resourceAttrItem } from "@nextgisweb/resource/api/resource-attr";

import type {
  CoreLayer,
  LayerLegendOptions,
} from "../../layer-adapter/CoreLayer";

function createResourceLegendLoader(resourceId: number) {
  const cache = new LoaderCache();
  return async ({ iconSize, signal }: LayerLegendOptions) => {
    const { items } = await route("render.resource_legend_symbols").get({
      query: { resources: [resourceId], icon_size: iconSize },
      signal,
      cache,
    });
    return items[0]?.legend_symbols ?? [];
  };
}

export function useResourceLegend(resourceId: number, enabled: boolean) {
  const [result, setResult] = useState<{
    resourceId: number;
    getLegend?: CoreLayer["getLegend"];
  }>();
  const resolved = result?.resourceId === resourceId;

  useEffect(() => {
    if (!enabled || resolved) return;

    const controller = new AbortController();
    const { signal } = controller;

    resourceAttrItem({
      resource: resourceId,
      attributes: [
        ["resource.interfaces"],
        ["resource.has_permission", "data.read"],
      ],
      cache: true,
      signal,
    })
      .then((resource) => {
        if (signal.aborted) return;

        const hasLegend =
          resource?.get("resource.interfaces")?.includes("ILegendSymbols") &&
          resource.get("resource.has_permission", "data.read");
        setResult({
          resourceId,
          getLegend: hasLegend
            ? createResourceLegendLoader(resourceId)
            : undefined,
        });
      })
      .catch((error) => {
        if (!signal.aborted) {
          console.error(error);
        }
      });

    return () => controller.abort();
  }, [enabled, resolved, resourceId]);

  return resolved ? result.getLegend : undefined;
}
