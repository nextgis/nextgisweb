import { lazy, useEffect } from "react";

import { onFeatureChange } from "@nextgisweb/feature-layer/feature-changes";
import { Space } from "@nextgisweb/gui/antd";
import { gettext } from "@nextgisweb/pyramid/i18n";
import { PhotoStore } from "@nextgisweb/webmap/photo/PhotoStore";
import type { TreeLayerStore } from "@nextgisweb/webmap/store/tree-store/TreeItemStore";
import type { PluginMenuItem, PluginState } from "@nextgisweb/webmap/type";
import type { WebMapPhotoTabProps } from "@nextgisweb/webmap/webmap-photo-tab/WebMapPhotoTab";

import { PluginBase } from "../PluginBase";

import PhotoIcon from "@nextgisweb/icon/material/photo";

const webmapPhotoTabLazy = lazy(
  () => import("@nextgisweb/webmap/webmap-photo-tab")
);

function PhotoChanges({ plugin }: { plugin: LayerPhotoPlugin }) {
  useEffect(() => {
    return onFeatureChange((layerId, change) => {
      plugin.findLayerStore(layerId)?.applyChanges(change);
    });
  }, [plugin]);

  return null;
}

export class LayerPhotoPlugin extends PluginBase {
  photoStore = new PhotoStore();

  renderMap = () => <PhotoChanges plugin={this} />;

  getPluginState(nodeData: TreeLayerStore): PluginState<TreeLayerStore> {
    const base = super.getPluginState(nodeData);
    if (this.display.isMobile) return { ...base, enabled: false };
    return base;
  }

  getMenuItem(nodeData: TreeLayerStore): PluginMenuItem {
    const store = this.photoStore.getLayer({ layerId: nodeData.layerId });
    store.ensureHasPhotos();

    return {
      icon: <PhotoIcon />,
      title: gettext("Watch photos"),
      order: 130,
      disabled: () => store.hasPhotos !== true,
      onClick: () => this.openPhotoPanel(nodeData),
    };
  }

  findLayerStore(layerId: number) {
    const item = this.display.treeStore
      .filter({ type: "layer", layerId })
      .find((i) => i.plugin[this.identity]);
    return item ? this.photoStore.getLayer({ layerId }) : undefined;
  }

  private openPhotoPanel(item: TreeLayerStore) {
    if (!item.isLayer()) return;
    const store = this.photoStore.getLayer({ layerId: item.layerId });
    this.display.tabsManager.addTab<WebMapPhotoTabProps>({
      key: `${item.layerId}:ph`,
      label: (
        <Space>
          <PhotoIcon />
          {item.label}
        </Space>
      ),
      component: webmapPhotoTabLazy,
      props: { store },
    });
  }
}
