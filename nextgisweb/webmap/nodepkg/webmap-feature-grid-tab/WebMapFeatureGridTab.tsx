import { runInAction } from "mobx";
import { observer } from "mobx-react-lite";
import Feature from "ol/Feature";
import WKT from "ol/format/WKT";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { FeatureGrid } from "@nextgisweb/feature-layer/feature-grid/FeatureGrid";
import { FeatureGridStore } from "@nextgisweb/feature-layer/feature-grid/FeatureGridStore";
import type { FeatureItem } from "@nextgisweb/feature-layer/type";
import type { NgwExtent } from "@nextgisweb/feature-layer/type/api";
import { message } from "@nextgisweb/gui/antd";
import type { NoticeType } from "@nextgisweb/gui/antd";
import { route } from "@nextgisweb/pyramid/api/route";
import { useInjection } from "@nextgisweb/pyramid/di";
import { useAbortController } from "@nextgisweb/pyramid/hook";
import { gettext } from "@nextgisweb/pyramid/i18n";
import FilterExtentBtn from "@nextgisweb/webmap/filter-extent-btn";
import { hasOlMap } from "@nextgisweb/webmap/ol/util/hasOlMap";
import ZoomToFilteredBtn from "@nextgisweb/webmap/zoom-to-filtered-btn";

import type { Display } from "../display";
import { useDisplayContext } from "../display/context";
import type { PluginBase } from "../plugin/PluginBase";
import type { FeatureLayerWebMapPluginConfig } from "../plugin/type";
import type { TreeLayerStore } from "../store/tree-store/TreeItemStore";

import { featureGridInjection } from "./featureGridInjection";

import GoToIcon from "@nextgisweb/icon/material/center_focus_weak";

const msgGoto = gettext("Go to");

const wkt = new WKT();

interface WebMapFeatureGridTabProps {
  plugin: PluginBase;
  item: TreeLayerStore;
}

const FilterExtentAction = observer(
  ({ display, store }: { display: Display; store: FeatureGridStore }) => {
    const { adapter } = display.map;

    if (display.isMobile || !hasOlMap(adapter)) return null;

    return (
      <FilterExtentBtn
        id={store.id}
        size={store.size}
        display={display}
        olMap={adapter.map}
        onGeomChange={(_, geomWKT) => {
          store.setQueryParams((prev) => ({
            ...prev,
            intersects: geomWKT,
          }));
        }}
      />
    );
  }
);

export const WebMapFeatureGridTab = observer(
  ({ plugin, item }: WebMapFeatureGridTabProps) => {
    const { layerId, filter, lastSyncedAt } = item;
    const filterRef = useRef(filter);
    const { display } = useDisplayContext();
    const featureGrids = useInjection(featureGridInjection);

    const [editorProps] = useState(() => ({ showGeometryTab: false }));

    const [messageApi, contextHolder] = message.useMessage();
    const { makeSignal } = useAbortController();

    const reloadLayer = useCallback(
      () => display.reloadResourceLayers(layerId),
      [display, layerId]
    );

    const store = useMemo(() => {
      const item = Object.values(
        display.treeStore.filter({ type: "layer", layerId })
      )[0];
      if (!item) return;

      if (!item || item.type !== "layer") return;

      const data = item.plugin[
        plugin.identity
      ] as FeatureLayerWebMapPluginConfig;

      const showMessage = (type: NoticeType, content: string) => {
        messageApi.open({
          type,
          content,
        });
      };

      const store = new FeatureGridStore({
        id: layerId,
        readonly: data.readonly ?? true,
        size: "small",
        cleanSelectedOnFilter: false,
        canCreate: false,
        globalFilterExpression: filterRef.current ?? undefined,
        onDelete: reloadLayer,
        onSave: reloadLayer,

        onOpen: ({ featureId, resourceId }) => {
          display.identify.identifyFeatureByAttrValue(
            resourceId,
            "id",
            featureId
          );
        },

        onSelect: (newVal) => {
          store.setSelectedIds(newVal);
          const fid = newVal[0];
          if (fid !== undefined) {
            route("feature_layer.feature.item", {
              id: layerId,
              fid,
            })
              .get<FeatureItem>({
                query: {
                  dt_format: "iso",
                  fields: [],
                  extensions: [],
                },
              })
              .then((feature) => {
                display.highlighter.highlight({
                  geom: wkt.readGeometry(feature.geom),
                  featureId: feature.id,
                  layerId,
                });
              });
          } else {
            display.highlighter.unhighlight((e) => e.layerId === layerId);
          }
        },
        actions: [
          {
            type: "button",
            key: "go-to",
            button: {
              title: msgGoto,
              icon: <GoToIcon />,
              disabled: (params) => !params?.selectedIds?.length,
              action: () => {
                const fid = store.selectedIds[0];
                if (fid !== undefined) {
                  route("feature_layer.feature.item", {
                    id: layerId,
                    fid,
                  })
                    .get<FeatureItem>({
                      query: {
                        dt_format: "iso",
                        fields: [],
                        extensions: [],
                      },
                    })
                    .then((feature) => {
                      if (feature.geom !== null) {
                        const geometry = wkt.readGeometry(feature.geom);
                        display.map.zoomToFeature(new Feature({ geometry }));
                      } else {
                        showMessage(
                          "warning",
                          gettext("Selected feature has no geometry")
                        );
                      }
                    });
                }
              },
            },
          },
        ],
        rightActions: [
          {
            type: "component",
            key: "zoom-to-filtered",
            content: ({ mode, ...props }) => (
              <ZoomToFilteredBtn
                {...props}
                showLabel={mode === "overflow"}
                queryParams={store.queryParams}
                onZoomToFiltered={(ngwExtent: NgwExtent) => {
                  display.map.zoomToNgwExtent(ngwExtent, {
                    displayProjection: display.displayProjection,
                  });
                }}
              />
            ),
          },
          {
            type: "component",
            key: "filter-extent",
            content: ({ mode }) =>
              mode === "full" && (
                <FilterExtentAction display={display} store={store} />
              ),
          },
        ],
      });

      return store;
    }, [display, layerId, messageApi, plugin.identity, reloadLayer]);

    const storeRef = useRef(store);

    useEffect(() => {
      storeRef.current = store;
    }, [store]);

    useEffect(() => {
      if (store) {
        store.setGlobalFilterExpression(filter ?? undefined);
      }
      filterRef.current = filter;
    }, [store, filter]);

    useEffect(() => {
      runInAction(() => {
        if (storeRef.current) {
          storeRef.current.loadFields({ signal: makeSignal() });
          storeRef.current.bumpVersion();
        }
      });
    }, [lastSyncedAt, makeSignal]);

    useEffect(() => {
      if (store) {
        return featureGrids.register(store);
      }
    }, [featureGrids, store]);

    useEffect(() => {
      if (!store) return;
      const highlightedFeatures = display.highlighter.highlighted;
      const selected: number[] = [];
      highlightedFeatures.forEach((e) => {
        if (e.layerId === layerId && e.featureId) {
          selected.push(Number(e.featureId));
        }
      });

      store.setSelectedIds(selected);
    }, [store, display.highlighter.highlighted, layerId]);

    if (!store) {
      return null;
    }

    return (
      <>
        {contextHolder}
        <FeatureGrid id={layerId} store={store} editorProps={editorProps} />
      </>
    );
  }
);

WebMapFeatureGridTab.displayName = "WebMapFeatureGridTab";
