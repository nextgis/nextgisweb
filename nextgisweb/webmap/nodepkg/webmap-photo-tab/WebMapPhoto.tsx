import { observer } from "mobx-react-lite";
import { Suspense, useEffect } from "react";

import { ActionToolbar } from "@nextgisweb/gui/action-toolbar";

import { useDisplayContext } from "../display/context";
import { PhotoPanel } from "../photo/PhotoPanel";

import type { WebMapPhotoStore } from "./WebMapPhotoStore";
import { registry } from "./registry";

import "./WebMapPhoto.less";

export interface WebMapPhotoProps {
  store: WebMapPhotoStore;
}

export const WebMapPhoto = observer(({ store }: WebMapPhotoProps) => {
  const { display } = useDisplayContext();
  const plugins = registry.queryAll();

  useEffect(() => store.subscribe(), [store]);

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
              <Tool store={store} display={display} pluginKey={key} />
            </Suspense>
          ),
        }))}
      />
      <PhotoPanel store={store.layerStore} {...store.panelHandlers} />
    </div>
  );
});

WebMapPhoto.displayName = "WebMapPhoto";
