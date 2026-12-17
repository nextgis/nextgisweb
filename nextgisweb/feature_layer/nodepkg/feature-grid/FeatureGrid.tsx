import { isEqual } from "lodash-es";
import { observer } from "mobx-react-lite";
import { useEffect, useRef, useState } from "react";

import { Empty } from "@nextgisweb/gui/antd";
import { LoadingWrapper } from "@nextgisweb/gui/component";
import { useAbortController } from "@nextgisweb/pyramid/hook";
import { useRouteGet } from "@nextgisweb/pyramid/hook/useRouteGet";
import { gettext } from "@nextgisweb/pyramid/i18n";

import { useFeatureLayer } from "../feature-changes";
import type { FeatureEditorWidgetProps } from "../feature-editor/type";

import { FeatureGridActions } from "./FeatureGridActions";
import { FeatureGridStore } from "./FeatureGridStore";
import FeatureTable from "./FeatureTable";
import TableConfigModal from "./component/TableConfigModal";
import type { FeatureGridProps } from "./type";

import RefreshIcon from "@nextgisweb/icon/material/refresh";
import TuneIcon from "@nextgisweb/icon/material/tune";

import "./FeatureGrid.less";

const msgSettingsTitle = gettext("Open table settings");
const msgRefreshTitle = gettext("Refresh table");

const loadingCol = () => "...";

export const FeatureGrid = observer(
  ({
    store: storeProp,
    editorProps,
    ...restProps
  }: {
    store?: FeatureGridStore;
    editorProps?: FeatureEditorWidgetProps;
  } & FeatureGridProps) => {
    const [store] = useState(
      () => storeProp || new FeatureGridStore(restProps)
    );
    const { makeSignal } = useAbortController();

    const {
      id,
      size,
      fields,
      version,
      queryParams,
      selectedIds,
      visibleFields,
      cleanSelectedOnFilter,
      showGridAggregation,
      bumpVersion,
      onSelect,
    } = store;

    useFeatureLayer(id, { onChange: bumpVersion });

    const { data: totalData, refresh: refreshTotal } = useRouteGet(
      "feature_layer.feature.count",
      { id }
    );
    const { data: resourceData, isLoading } = useRouteGet("resource.item", {
      id,
    });

    useEffect(() => {
      // Do not refresh on init version
      if (version) {
        refreshTotal();
      }
    }, [refreshTotal, version]);

    useEffect(() => {
      if (resourceData) {
        const featureLayer = resourceData.feature_layer;

        const versioning = featureLayer?.versioning?.enabled ?? false;
        if (versioning) {
          store.setVersioning(true);
        }
        store.loadFields({ signal: makeSignal() });
      }
    }, [resourceData, store, makeSignal]);

    const prevSelectedIds = useRef(selectedIds);
    useEffect(() => {
      if (onSelect) {
        if (!isEqual(selectedIds, prevSelectedIds.current)) {
          prevSelectedIds.current = [...selectedIds];
          onSelect(selectedIds || []);
        }
      }
    }, [onSelect, selectedIds]);

    if (!totalData || isLoading) {
      return <LoadingWrapper />;
    }

    return (
      <div className="ngw-feature-layer-feature-grid">
        <FeatureGridActions
          store={store}
          editorProps={editorProps}
          rightActions={[
            {
              type: "button",
              key: "refresh",
              button: {
                title: msgRefreshTitle,
                type: "text",
                icon: <RefreshIcon />,
                iconOnly: true,
                onClick: bumpVersion,
                size,
              },
            },
            {
              type: "button",
              key: "settings",
              button: {
                title: msgSettingsTitle,
                type: "text",
                icon: <TuneIcon />,
                iconOnly: true,
                onClick: () => store.setSettingsOpen(!store.settingsOpen),
                size,
              },
            },
          ]}
        />

        <FeatureTable
          resourceId={id}
          fields={fields}
          versioning={store.versioning}
          empty={() => <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} />}
          total={totalData.total_count}
          showGridAggregation={showGridAggregation}
          version={version}
          selectedIds={selectedIds}
          loadingCol={loadingCol}
          setSelectedIds={store.setSelectedIds}
          queryParams={queryParams || undefined}
          visibleFields={visibleFields}
          cleanSelectedOnFilter={cleanSelectedOnFilter}
        />
        <TableConfigModal store={store} />
      </div>
    );
  }
);

FeatureGrid.displayName = "FeatureGrid";
