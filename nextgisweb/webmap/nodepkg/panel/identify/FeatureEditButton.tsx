import { lazy, useMemo } from "react";

import { useShowModal } from "@nextgisweb/gui";
import { Button } from "@nextgisweb/gui/antd";
import { useInjection } from "@nextgisweb/pyramid/di";
import { gettext } from "@nextgisweb/pyramid/i18n";
import type { Display } from "@nextgisweb/webmap/display";
import type { TreeItemConfig } from "@nextgisweb/webmap/type/TreeItems";
import { featureGridInjection } from "@nextgisweb/webmap/webmap-feature-grid-tab/featureGridInjection";

import type { FeatureEditButtonProps } from "./identification";

import EditIcon from "@nextgisweb/icon/material/edit/fill";

const FeatureEditorModalLazy = lazy(
  () => import("@nextgisweb/feature-layer/feature-editor-modal")
);

const isLayerReadOnly = (display: Display, config: TreeItemConfig): boolean => {
  const pluginName = "@nextgisweb/webmap/plugin/feature-layer";

  if (display.isTinyMode && !display.isTinyModePlugin(pluginName)) {
    return false;
  }
  if (config.type === "layer") {
    const configLayerPlugin = config.plugin[pluginName];
    const readOnly = configLayerPlugin?.readonly;
    return !readOnly;
  }
  return false;
};

const editLayerEnabled = (display: Display, layerId: number): boolean => {
  return display.treeStore
    .filter({
      type: "layer",
      layerId,
    })
    .some((c) => isLayerReadOnly(display, c));
};

export const FeatureEditButton = ({
  display,
  resourceId,
  featureId,
  onUpdate,
}: FeatureEditButtonProps) => {
  const editEnabled = useMemo<boolean>(
    () => editLayerEnabled(display, resourceId),
    [display, resourceId]
  );
  const { showModal, modalHolder, isLoading } = useShowModal();
  const featureGrids = useInjection(featureGridInjection);

  if (!editEnabled) {
    return null;
  }

  const edit = () => {
    showModal(FeatureEditorModalLazy, {
      editorOptions: {
        featureId,
        resourceId,
        showGeometryTab: false,
        onSave: () => {
          display.reloadResourceLayers(resourceId);
          onUpdate();
          featureGrids.refresh({ layerId: resourceId });
        },
      },
    });
  };

  return (
    <>
      {modalHolder}
      <Button
        type="text"
        size="small"
        loading={isLoading}
        icon={<EditIcon />}
        title={gettext("Edit feature")}
        onClick={edit}
      />
    </>
  );
};
