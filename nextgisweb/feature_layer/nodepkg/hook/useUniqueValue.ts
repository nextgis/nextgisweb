import { useEffect, useMemo, useRef, useState } from "react";

import type { UniqueValuesResult } from "@nextgisweb/feature-layer/type/api";
import { errorModal } from "@nextgisweb/gui/error";
import { useMemoDebounce, useRoute } from "@nextgisweb/pyramid/hook";

export function useUniqueValue({
  resourceId,
  keyname,
  search,
  startLoading,
}: {
  resourceId: number;
  keyname: string;
  search: string;
  startLoading: boolean;
}) {
  const [data, setData] = useState<UniqueValuesResult>();
  const debouncedInput = useMemoDebounce(search, 500);

  const { route, abort, isLoading } = useRoute("feature_layer.aggregate", {
    id: resourceId,
  });

  const overflowRef = useRef(false);

  const filter = useMemo(() => {
    if (overflowRef.current && debouncedInput.trim()) {
      const escapedValue = debouncedInput.replace(/[%_\\]/g, "\\$&");
      return ["all", ["ilike", ["get", keyname], `%${escapedValue}%`]];
    }
    return null;
  }, [keyname, debouncedInput]);

  useEffect(() => {
    overflowRef.current = false;
    setData(undefined);
  }, [keyname, resourceId]);

  useEffect(() => {
    if (!startLoading) return;

    let canceled = false;
    abort();
    route
      .post({
        json: {
          items: [
            {
              type: "unique_values",
              field: keyname,
              order: "count_desc",
              include_counts: true,
              limit: 1000,
            },
          ],
          filter: filter ?? [],
        },
      })
      .then(({ items }) => {
        if (canceled) return;

        const result = items.find((item) => item.type === "unique_values");
        if (!result) return;

        if (result.overflow) {
          overflowRef.current = true;
        }
        setData(result);
      })
      .catch((e) => {
        if (!canceled) errorModal(e);
      });

    return () => {
      canceled = true;
      abort();
    };
  }, [abort, keyname, route, filter, startLoading]);

  const options = useMemo(() => {
    if (!data) return [];

    return data.buckets
      .filter((bucket) => bucket.key !== null)
      .map(({ key, count }) => ({
        label: `${String(key)}${count !== undefined ? ` (${count})` : ""}`,
        value: String(key),
      }));
  }, [data]);

  return { options, isLoading };
}
