import { useCallback, useState } from "react";

import { ActionToolbar } from "@nextgisweb/gui/action-toolbar";
import {
  CheckboxValue,
  Flex,
  Spin,
  message,
  theme,
} from "@nextgisweb/gui/antd";
import { gettext } from "@nextgisweb/pyramid/i18n";

import { useDisplayContext } from "../display/context";
import type { PhotoLayerStore } from "../photo/PhotoLayerStore";
import { PhotoPanel } from "../photo/PhotoPanel";

import { usePhotoExtentFilter } from "./hook/usePhotoExtentFilter";
import { usePhotoGeometries } from "./hook/usePhotoGeometries";
import { usePhotoTracking } from "./hook/usePhotoTracking";

import "./WebMapPhoto.less";

interface PhotoControlProps {
  label: string;
  enabled: boolean;
  loading: boolean;
  onChange: (value: boolean) => void;
}

function PhotoControl({
  label,
  enabled,
  loading,
  onChange,
}: PhotoControlProps) {
  const { token } = theme.useToken();

  return (
    <Flex align="center" gap="small">
      {loading ? (
        <Spin size="small" style={{ width: token.controlInteractiveSize }} />
      ) : (
        <CheckboxValue value={enabled} onChange={onChange} />
      )}
      <span>{label}</span>
    </Flex>
  );
}

export interface WebMapPhotoProps {
  store: PhotoLayerStore;
}

export function WebMapPhoto({ store }: WebMapPhotoProps) {
  const { display } = useDisplayContext();
  const [trackingEnabled, setTrackingEnabled] = useState(false);
  const [extentFilterEnabled, setExtentFilterEnabled] = useState(false);
  const [messageApi, contextHolder] = message.useMessage();

  const onError = useCallback(() => {
    setTrackingEnabled(false);
    setExtentFilterEnabled(false);
    messageApi.error(gettext("Failed to load geometries for photos"));
  }, [messageApi]);

  const geometries = usePhotoGeometries(
    store.layerId,
    display.map.displaySrsId,
    trackingEnabled || extentFilterEnabled,
    onError
  );
  const onFeatureHover = usePhotoTracking(
    display,
    store.layerId,
    trackingEnabled ? geometries : undefined
  );
  usePhotoExtentFilter(
    store,
    display.map,
    extentFilterEnabled ? geometries : undefined
  );

  return (
    <div className="ngw-webmap-photo">
      {contextHolder}
      <ActionToolbar
        size="small"
        style={{ paddingInline: 8 }}
        actions={[
          {
            key: "tracking",
            type: "component",
            content: (
              <PhotoControl
                label={gettext("Track on map")}
                enabled={trackingEnabled}
                loading={trackingEnabled && !geometries}
                onChange={setTrackingEnabled}
              />
            ),
          },
          {
            key: "extent",
            type: "component",
            content: (
              <PhotoControl
                label={gettext("Filter by map extent")}
                enabled={extentFilterEnabled}
                loading={extentFilterEnabled && !geometries}
                onChange={setExtentFilterEnabled}
              />
            ),
          },
        ]}
      />
      <PhotoPanel store={store} onFeatureHover={onFeatureHover} />
    </div>
  );
}
