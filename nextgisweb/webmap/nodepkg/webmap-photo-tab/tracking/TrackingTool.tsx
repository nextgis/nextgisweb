import { observer } from "mobx-react-lite";
import { useEffect } from "react";

import { gettext } from "@nextgisweb/pyramid/i18n";
import type { HighlightEvent } from "@nextgisweb/webmap/highlight-store/HighlightStore";

import type { PhotoToolPluginProps } from "../registry";
import { useGeometryTool } from "../useGeometryTool";

const msgTrackOnMap = gettext("Track on map");
const msgTrackingFailed = gettext(
  "Failed to load geometries for photo tracking"
);

const TrackingTool = observer(
  ({ store, display, pluginKey }: PhotoToolPluginProps) => {
    const { geometries, control } = useGeometryTool(
      store,
      msgTrackOnMap,
      msgTrackingFailed
    );
    const { layerId } = store.layerStore;

    useEffect(() => {
      if (!geometries) return;
      let highlighted: HighlightEvent | undefined;

      const clearHighlight = () => {
        if (!highlighted) return;
        display.highlighter.unhighlight((event) => event === highlighted);
        highlighted = undefined;
      };

      const unregister = store.registerPanelHandlers(pluginKey, {
        onFeatureHover(featureId) {
          const geom = geometries.get(featureId);
          if (!geom) {
            clearHighlight();
            return;
          }
          highlighted = { geom, featureId, layerId };
          display.highlighter.highlight(highlighted);
          display.map.panToGeom(geom);
        },
      });

      return () => {
        unregister();
        clearHighlight();
      };
    }, [geometries, pluginKey, store, display, layerId]);

    return control;
  }
);

export default TrackingTool;
