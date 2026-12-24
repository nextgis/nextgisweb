import { observer } from "mobx-react-lite";
import { useEffect, useMemo, useState } from "react";

import { gettext } from "@nextgisweb/pyramid/i18n";
import type { PhotoTransform } from "@nextgisweb/webmap/photo/PhotoLayerStore";
import { usePhotoTransform } from "@nextgisweb/webmap/photo/hook/usePhotoTransform";

import type { PhotoToolPluginProps } from "../registry";
import { useGeometryTool } from "../useGeometryTool";

const msgFilterByMapExtent = gettext("Filter by map extent");
const msgExtentFilterFailed = gettext("Failed to filter photos by map extent");

const ExtentFilterTool = observer(
  ({ store, display }: PhotoToolPluginProps) => {
    const { map } = display;
    const { geometries, control } = useGeometryTool(
      store,
      msgFilterByMapExtent,
      msgExtentFilterFailed
    );
    const [extent, setExtent] = useState(() => map.getExtent());
    const enabled = !!geometries;

    useEffect(() => {
      if (!enabled) return;
      const updateExtent = () => setExtent(map.getExtent());
      updateExtent();
      return map.adapter.subscribeMoveEnd(updateExtent);
    }, [map, enabled]);

    const transform = useMemo<PhotoTransform | undefined>(() => {
      if (!geometries) return undefined;
      const ids = new Set<number>();
      for (const [id, geometry] of geometries) {
        if (geometry.intersectsExtent(extent)) ids.add(id);
      }
      return (features) => features.filter((feature) => ids.has(feature.id));
    }, [extent, geometries]);
    usePhotoTransform(store.layerStore, "extent", transform);

    return control;
  }
);

export default ExtentFilterTool;
