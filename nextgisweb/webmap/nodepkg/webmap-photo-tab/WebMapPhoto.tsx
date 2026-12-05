import { observer } from "mobx-react-lite";
import { Suspense, useCallback, useEffect, useState } from "react";

import { ActionToolbar } from "@nextgisweb/gui/action-toolbar";
import { getPhotoKey } from "@nextgisweb/webmap/photo/PhotoLayerStore";
import type {
  Photo,
  PhotoLayerStore,
} from "@nextgisweb/webmap/photo/PhotoLayerStore";

import { useDisplayContext } from "../display/context";
import { PhotoPanel } from "../photo/PhotoPanel";

import { registry } from "./registry";

import "./WebMapPhoto.less";

export interface WebMapPhotoProps {
  store: PhotoLayerStore;
}

export const WebMapPhoto = observer(({ store }: WebMapPhotoProps) => {
  const { layerId } = store;
  const { display } = useDisplayContext();
  const plugins = registry.queryAll();

  const [selectedKey, setSelectedKey] = useState<string>();

  const selectedPhoto = selectedKey
    ? store.visiblePhotos?.find((p) => getPhotoKey(p) === selectedKey)
    : undefined;

  const select = useCallback((photo: Photo) => {
    const key = getPhotoKey(photo);
    setSelectedKey((prev) => (prev === key ? undefined : key));
  }, []);

  const selectedFeatureId = selectedPhoto?.featureId;

  useEffect(() => {
    if (selectedFeatureId === undefined) return;
    let cancelled = false;
    display.highlighter
      .highlightById(selectedFeatureId, layerId)
      .then(({ geom }) => {
        if (cancelled) return;
        display.map.panToGeom(geom);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
      display.highlighter.unhighlight(
        (e) => e.layerId === layerId && e.featureId === selectedFeatureId
      );
    };
  }, [display.highlighter, display.map, layerId, selectedFeatureId]);

  return (
    <div className="ngw-webmap-photo">
      <ActionToolbar
        size="small"
        style={{ paddingInline: 8 }}
        actions={plugins.map(({ key, component: Tool }) => ({
          key,
          type: "component",
          content: (
            <Suspense>
              <Tool store={store} display={display} />
            </Suspense>
          ),
        }))}
      />
      <PhotoPanel
        store={store}
        selectedKey={selectedPhoto && selectedKey}
        onSelectPhoto={select}
      />
    </div>
  );
});

WebMapPhoto.displayName = "WebMapPhoto";
