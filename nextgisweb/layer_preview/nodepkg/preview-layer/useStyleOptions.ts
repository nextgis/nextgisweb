import { useState } from "react";

import { useAbortController } from "@nextgisweb/pyramid/hook";
import { resourceAttrItems } from "@nextgisweb/resource/api/resource-attr";

async function loadStyleOptions(resourceId: number, signal: AbortSignal) {
  const items = await resourceAttrItems({
    resources: { type: "search", parent: resourceId },
    attributes: [
      ["resource.display_name"],
      ["resource.interfaces"],
      ["resource.has_permission", "data.read"],
    ],
    signal,
  });
  return items
    .filter((item) => {
      const interfaces = item.get("resource.interfaces");
      return (
        interfaces?.includes("IRenderableStyle") &&
        interfaces.includes("ILegendSymbols") &&
        item.get("resource.has_permission", "data.read")
      );
    })
    .map((item) => ({
      value: item.id,
      label: item.get("resource.display_name"),
    }));
}

export function useStyleOptions(resourceId: number) {
  const { makeSignal } = useAbortController();
  const [styles, setStyles] =
    useState<Awaited<ReturnType<typeof loadStyleOptions>>>();
  const [loading, setLoading] = useState(false);

  async function ensureStyleOptions() {
    if (styles !== undefined || loading) return;

    const signal = makeSignal();
    setLoading(true);
    try {
      const result = await loadStyleOptions(resourceId, signal);
      if (!signal.aborted) {
        setStyles(result);
      }
    } catch (error) {
      if (!signal.aborted) {
        console.error(error);
      }
    } finally {
      if (!signal.aborted) {
        setLoading(false);
      }
    }
  }

  return { styles, loading, ensureStyleOptions };
}
