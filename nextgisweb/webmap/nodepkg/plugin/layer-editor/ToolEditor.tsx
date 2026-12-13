import { observer } from "mobx-react-lite";
import VectorSource from "ol/source/Vector";
import { lazy, useCallback, useEffect, useMemo, useRef, useState } from "react";

import { errorModal } from "@nextgisweb/gui/error";
import { useShowModal } from "@nextgisweb/gui/index";
import { useInjection } from "@nextgisweb/pyramid/di";
import { gettextf } from "@nextgisweb/pyramid/i18n";
import { useDisplayContext } from "@nextgisweb/webmap/display/context";
import { ButtonControl } from "@nextgisweb/webmap/map-component";
import type { MapControlProps } from "@nextgisweb/webmap/map-component";
import { useMapContext } from "@nextgisweb/webmap/map-component/context/useMapContext";
import MapToolbarControl from "@nextgisweb/webmap/map-component/control/MapToolbarControl";
import { useToggleGroupItem } from "@nextgisweb/webmap/map-component/control/toggle-group";
import { hasOlMap } from "@nextgisweb/webmap/ol/util/hasOlMap";
import type { TreeLayerStore } from "@nextgisweb/webmap/store/tree-store/TreeItemStore";
import { featureGridInjection } from "@nextgisweb/webmap/webmap-feature-grid-tab/featureGridInjection";

import { EditableResource } from "./EditableResource";
import { saveChanges } from "./editor-api";
import { DrawMode } from "./modes/DrawMode";
import type { SnapSettings } from "./type";
import { setItemsEditable } from "./util/setItemsEditable";

import ExitIcon from "@nextgisweb/icon/material/save";

type ToolEditorProps = MapControlProps & { groupId: string };

const FinishEditingDialogLazy = lazy(
  () =>
    import("@nextgisweb/webmap/ui/finish-editing-dialog/FinishEditingDialog")
);

const ToolEditor = observer(
  ({ order = 0, position, groupId }: ToolEditorProps) => {
    const { display } = useDisplayContext();
    const featureGrids = useInjection(featureGridInjection);
    const { mapStore } = useMapContext();
    const { adapter } = mapStore;
    const olMap = hasOlMap(adapter) ? adapter.map : undefined;
    const { activate, deactivate, isActive } = useToggleGroupItem(groupId);

    const [snapSettings, setSnapSettings] = useState<SnapSettings>({
      vertex: false,
      edge: true,
      intersection: false,
    });
    const [editingMode, setEditingMode] = useState<string | null>(
      DrawMode.displayName
    );

    const { showModal, modalStore, modalHolder } = useShowModal();

    const [source] = useState(() => new VectorSource());

    const [editableItems, setEditableItems] = useState<TreeLayerStore[]>([]);

    useEffect(() => {
      display.setEditingInProgress(editableItems.length > 0);
      return () => display.setEditingInProgress(false);
    }, [display, editableItems.length]);

    const dirtyRef = useRef<Map<number, boolean>>(new Map());

    const { treeStore } = display;

    const displayItemIdRef = useRef<number | undefined>(undefined);
    useEffect(() => {
      displayItemIdRef.current = display.item?.id;
    }, [display.item]);

    const prevEditableRef = useRef<TreeLayerStore[]>(editableItems);
    useEffect(() => {
      const getKey = (i: TreeLayerStore) => i.id;
      const prev = prevEditableRef.current;

      const items = treeStore.editableLayers;

      const currKeys = new Set(items.map(getKey));
      const stopped = prev
        .filter((it) => !currKeys.has(getKey(it)))
        .filter((it) => dirtyRef.current.get(getKey(it)));

      const proceed = () => {
        setEditableItems(items);
        prevEditableRef.current = items;
      };
      if (stopped.length) {
        showModal(FinishEditingDialogLazy, {
          onSave: async () => {
            for (const item of stopped) {
              try {
                await saveChanges({
                  display,
                  source,
                  item,
                });
                featureGrids.refresh({ resetQuery: true });
              } catch (er) {
                await new Promise<void>((resolve) => {
                  errorModal(er, {
                    modalStore,
                    afterClose: resolve,
                  });
                });
                setItemsEditable(treeStore, [item.id], true);
                return;
              }
            }
            proceed();
          },
          onUndo: proceed,
          onContinue: () => {
            setItemsEditable(
              treeStore,
              stopped.map((it) => it.id),
              true
            );
          },
        });
      } else {
        proceed();
      }
    }, [
      source,
      display,
      treeStore.editableLayers,
      treeStore,
      modalStore,
      featureGrids,
      showModal,
    ]);

    const stopEditing = useCallback(() => {
      if (displayItemIdRef.current !== undefined) {
        setItemsEditable(treeStore, [displayItemIdRef.current], false);
      }
    }, [treeStore]);

    const onError = useCallback(
      (er: unknown) => {
        errorModal(er, {
          modalStore,
          afterClose: stopEditing,
        });
      },
      [modalStore, stopEditing]
    );

    const curentSelectedIsEditable = useMemo(() => {
      const itemId = display.item?.id;
      return (
        itemId !== undefined && !!editableItems.find((it) => itemId === it.id)
      );
    }, [display.item, editableItems]);

    useEffect(() => {
      if (editingMode && editableItems.length) {
        if (curentSelectedIsEditable) {
          activate();
          return;
        }
      }
      deactivate();
    }, [
      curentSelectedIsEditable,
      editableItems.length,
      editableItems,
      editingMode,
      deactivate,
      activate,
    ]);

    if (!olMap || !editableItems.length) {
      return null;
    }
    return (
      <>
        {modalHolder}

        <MapToolbarControl
          order={order}
          position={position}
          margin
          direction="vertical"
          gap={2}
          style={{ paddingTop: "20px" }}
          id="editor-toolbar"
        >
          {editableItems.map(({ id, layerId }) => (
            <EditableResource
              key={id}
              olMap={olMap}
              source={source}
              snapSettings={snapSettings}
              enabled={display.item?.id === id}
              resourceId={layerId}
              editingMode={isActive ? editingMode : null}
              onSnapSettingsChange={setSnapSettings}
              onEditingMode={setEditingMode}
              onDirtyChange={(val) => {
                dirtyRef.current.set(id, val);
              }}
              onError={onError}
            />
          ))}
          {curentSelectedIsEditable && (
            <>
              <ButtonControl
                title={gettextf("Stop editing layer: {layer}")({
                  layer: display.item?.label || "",
                })}
                order={100}
                onClick={stopEditing}
              >
                <ExitIcon />
              </ButtonControl>
            </>
          )}
        </MapToolbarControl>
      </>
    );
  }
);

ToolEditor.displayName = "ToolEditor";

export default ToolEditor;
