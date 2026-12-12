import { observer } from "mobx-react-lite";
import { lazy, useCallback, useMemo } from "react";
import type { ReactNode } from "react";

import { useShowModal } from "@nextgisweb/gui";
import {
  ActionToolbar,
  ActionToolbarButton,
} from "@nextgisweb/gui/action-toolbar";
import type {
  ActionToolbarAction,
  ActionToolbarRenderProps,
} from "@nextgisweb/gui/action-toolbar";
import { Button, Input, Space } from "@nextgisweb/gui/antd";
import { useConfirm } from "@nextgisweb/gui/hook/useConfirm";
import {
  AddIcon,
  DeleteIcon,
  EditIcon,
  OpenInNewIcon,
} from "@nextgisweb/gui/icon";
import { routeURL } from "@nextgisweb/pyramid/api";
import { useRouteGet } from "@nextgisweb/pyramid/hook/useRouteGet";
import { gettext } from "@nextgisweb/pyramid/i18n";
import type Routes from "@nextgisweb/pyramid/type/route";
import { useResource } from "@nextgisweb/resource/hook/useResource";
import type { CompositeRead } from "@nextgisweb/resource/type/api";

import type { FeatureEditorWidgetProps } from "../feature-editor/type";
import type { FilterExpressionString } from "../feature-filter/type";
import FilteredCount from "../filtered-count/FilteredCount";
import { ResourceFeatureFilterModalLazy } from "../resource-feature-filter/ResourceFeatureFilterModalLazy";

import type { FeatureGridStore } from "./FeatureGridStore";
import { deleteFeatures } from "./api/deleteFeatures";
import { ExportAction } from "./component/ExportAction";
import type { ActionProps } from "./type";

import FilterAltIcon from "@nextgisweb/icon/material/filter_alt/outline";
import VisibilityIcon from "@nextgisweb/icon/material/visibility";

const msgOpenTitle = gettext("Open");
const msgOpenOnNewPage = gettext("Open on a new page");
const msgDeleteTitle = gettext("Delete");
const msgEditTitle = gettext("Edit");
const msgEditOnNewPage = gettext("Edit on a new page");
const msgCreate = gettext("Create");

const msgSearchPlaceholder = gettext("Search...");
const msgFilterTitle = gettext("Advanced filter");

const FeatureDisplayModalLazy = lazy(() => import("../feature-display-modal"));
const FeatureEditorModalLazy = lazy(() => import("../feature-editor-modal"));

export const FeatureGridActions = observer(
  ({
    store,
    children,
    editorProps,
    rightActions: extraActions = [],
  }: {
    store: FeatureGridStore;
    children?: ReactNode;
    editorProps?: FeatureEditorWidgetProps;
    rightActions?: ActionToolbarAction<ActionProps>[];
  }) => {
    const {
      id,
      size,
      actions: propActions,
      readonly,
      canCreate,
      queryParams,
      selectedIds,
      rightActions: propRightActions,
      editOnNewPage,
      filterExpression,
      beforeDelete,
      deleteError,
      onDelete,
      onSave: onSaveProp,
      onOpen,
    } = store;

    const { isExportAllowed } = useResource({ id });
    const { data: resourceData } = useRouteGet("resource.item", { id });

    const { confirmDelete, contextHolder } = useConfirm();
    const { showModal, modalHolder } = useShowModal();

    const goTo = useCallback(
      (
        path: keyof Pick<
          Routes,
          "feature_layer.feature.update" | "feature_layer.feature.show"
        >
      ) => {
        if (selectedIds.length) {
          window.open(routeURL(path, { id, feature_id: selectedIds[0] }));
        }
      },
      [id, selectedIds]
    );

    const handleDelete = useCallback(async () => {
      const featureIds = [...selectedIds];
      if (beforeDelete) {
        beforeDelete(featureIds);
      }
      try {
        await deleteFeatures({
          resourceId: id,
          featureIds,
        });
        if (onDelete) {
          onDelete(featureIds);
        }
      } catch {
        if (deleteError) {
          deleteError(featureIds);
        }
      }
      store.setSelectedIds([]);
      store.bumpVersion();
    }, [selectedIds, beforeDelete, store, id, onDelete, deleteError]);

    const onOpenClick = useCallback(() => {
      if (selectedIds.length) {
        const featureId = selectedIds[0];
        if (onOpen) {
          onOpen({ featureId, resourceId: id });
        } else {
          showModal(FeatureDisplayModalLazy, {
            featureId,
            resourceId: id,
          });
        }
      }
    }, [selectedIds, id, showModal, onOpen]);

    const onSave = useCallback(
      (item?: CompositeRead) => {
        if (onSaveProp) {
          onSaveProp(item);
        }
        store.bumpVersion();
      },
      [onSaveProp, store]
    );

    const handleFilterApply = useCallback(
      (filter: FilterExpressionString | undefined) => {
        store.setFilterExpression(filter);

        store.bumpVersion();
      },
      [store]
    );

    const handleAdvancedFilterClick = useCallback(() => {
      showModal(ResourceFeatureFilterModalLazy, {
        resourceId: id,
        value: filterExpression || undefined,
        onApply: handleFilterApply,
      });
    }, [showModal, id, filterExpression, handleFilterApply]);

    const defActions: ActionToolbarAction<ActionProps>[] = [
      {
        type: "component",
        key: "feature-item-open",
        priority: 2,
        content: ({ mode }) => (
          <Space.Compact block={mode === "overflow"}>
            <ActionToolbarButton
              title={mode === "compact" ? msgOpenTitle : undefined}
              disabled={!selectedIds.length}
              size={size}
              onClick={onOpenClick}
              icon={mode === "full" ? undefined : <VisibilityIcon />}
            >
              {mode !== "compact" && msgOpenTitle}
            </ActionToolbarButton>

            {mode === "full" && (
              <Button
                key="open-new-page"
                title={msgOpenOnNewPage}
                disabled={!selectedIds.length}
                size={size}
                onClick={() => {
                  if (selectedIds.length) {
                    goTo("feature_layer.feature.show");
                  }
                }}
                icon={<OpenInNewIcon />}
              />
            )}
          </Space.Compact>
        ),
      },
    ];

    if (!readonly) {
      defActions.push(
        {
          type: "component",
          key: "feature-item-edit",
          priority: 2,
          content: ({ mode }) => (
            <Space.Compact
              orientation={mode === "overflow" ? "vertical" : "horizontal"}
              block={mode === "overflow"}
            >
              {canCreate && (
                <ActionToolbarButton
                  title={mode === "compact" ? msgCreate : undefined}
                  size={size}
                  icon={<AddIcon />}
                  onClick={() => {
                    showModal(FeatureEditorModalLazy, {
                      editorOptions: {
                        resourceId: id,
                        onSave,
                        ...(editorProps ?? {}),
                      },
                    });
                  }}
                >
                  {mode !== "compact" && msgCreate}
                </ActionToolbarButton>
              )}
              <ActionToolbarButton
                title={mode === "compact" ? msgEditTitle : undefined}
                disabled={!selectedIds.length}
                size={size}
                icon={<EditIcon />}
                onClick={() => {
                  if (selectedIds.length) {
                    const featureId = selectedIds[0];
                    showModal(FeatureEditorModalLazy, {
                      editorOptions: {
                        featureId,
                        resourceId: id,
                        onSave: (e) => {
                          if (onSave) {
                            onSave(e);
                          }
                          store.bumpVersion();
                        },
                        ...(editorProps ?? {}),
                      },
                    });
                  }
                }}
              >
                {mode !== "compact" && msgEditTitle}
              </ActionToolbarButton>
              {editOnNewPage && mode === "full" && (
                <Button
                  key="leftButton"
                  title={msgEditOnNewPage}
                  disabled={!selectedIds.length}
                  size={size}
                  onClick={() => {
                    goTo("feature_layer.feature.update");
                  }}
                  icon={<OpenInNewIcon />}
                />
              )}
            </Space.Compact>
          ),
        },
        {
          type: "button",
          key: "delete",
          button: {
            onClick: () => {
              confirmDelete({ onOk: handleDelete });
            },
            icon: <DeleteIcon />,
            title: msgDeleteTitle,
            danger: true,
            disabled: !selectedIds.length,
            size,
          },
        }
      );
    }

    let advancedButton = undefined;
    if (
      resourceData?.resource?.interfaces?.includes("IFilterableFeatureLayer")
    ) {
      advancedButton = (
        <Button
          title={msgFilterTitle}
          icon={<FilterAltIcon />}
          onClick={handleAdvancedFilterClick}
          size={size}
          type={filterExpression ? "primary" : "default"}
        />
      );
    }

    const filteredCountAction = useMemo(
      () =>
        ({ mode }: ActionToolbarRenderProps) => (
          <FilteredCount store={store} showLabel={mode === "overflow"} />
        ),
      [store]
    );

    const exportAction = useMemo(
      () =>
        ({ mode }: ActionToolbarRenderProps) => (
          <ExportAction
            store={store}
            showLabel={mode !== "compact"}
            showModal={showModal}
          />
        ),
      [showModal, store]
    );

    const rightActions: ActionToolbarAction<ActionProps>[] = [
      {
        type: "component",
        key: "feature-count",
        content: filteredCountAction,
      },
      {
        type: "component",
        key: "search",
        priority: 3,
        minWidth: 112,
        content: (
          <div style={{ minWidth: 0 }}>
            <Space.Compact>
              <Input
                value={queryParams?.ilike}
                placeholder={msgSearchPlaceholder}
                onChange={(e) => {
                  const search = e.target.value;
                  store.setQueryParams((prev) => {
                    const params = { ...prev };
                    if (search) {
                      params.ilike = search;
                    } else {
                      delete params.ilike;
                    }
                    return params;
                  });
                }}
                allowClear
                size={size}
              />
              {advancedButton}
            </Space.Compact>
          </div>
        ),
      },
    ];

    if (isExportAllowed) {
      rightActions.push({
        type: "component",
        key: "export",
        content: exportAction,
      });
    }
    rightActions.push(...extraActions, ...propRightActions);

    const actionProps: ActionProps = useMemo(
      () => ({ selectedIds, id }),
      [selectedIds, id]
    );

    return (
      <ActionToolbar
        size={size}
        actions={[...defActions, ...propActions]}
        rightActions={rightActions}
        actionProps={actionProps}
      >
        {contextHolder}
        {modalHolder}
        {children}
      </ActionToolbar>
    );
  }
);

FeatureGridActions.displayName = "FeatureGridActions";
