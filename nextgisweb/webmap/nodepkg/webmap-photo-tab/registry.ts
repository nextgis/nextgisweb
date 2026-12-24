/** @registry */
import type { FC, LazyExoticComponent } from "react";

import { pluginRegistry } from "@nextgisweb/jsrealm/plugin";
import type { Display } from "@nextgisweb/webmap/display";

import type { WebMapPhotoStore } from "./WebMapPhotoStore";

export interface PhotoToolPluginProps {
  store: WebMapPhotoStore;
  display: Display;
  pluginKey: string;
}

export interface PhotoToolPlugin {
  key: string;
  order?: number;
  component: LazyExoticComponent<FC<PhotoToolPluginProps>>;
}

export const registry = pluginRegistry<PhotoToolPlugin>(MODULE_NAME, {
  sortKeyFn: (p) => p.order ?? 0,
});
