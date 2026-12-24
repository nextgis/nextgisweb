import { useEffect, useEffectEvent, useMemo } from "react";

import type { FeatureChange } from "../FeatureChanges";
import { getFeatureLayer } from "../FeatureLayerState";

export interface UseFeatureLayerOptions {
  onChange?: (change: FeatureChange) => void;
}

export function useFeatureLayer(
  resourceId: number,
  { onChange }: UseFeatureLayerOptions = {}
) {
  const layer = useMemo(() => getFeatureLayer(resourceId), [resourceId]);
  const handleChange = useEffectEvent((change: FeatureChange) =>
    onChange?.(change)
  );
  const subscribe = !!onChange;

  useEffect(() => {
    if (subscribe)
      return layer.subscribe((change) => {
        handleChange(change);
      });
  }, [layer, subscribe]);

  return layer;
}
