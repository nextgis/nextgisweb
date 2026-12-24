import { useEffect, useState } from "react";

import {
  CheckboxValue,
  Flex,
  Spin,
  message,
  theme,
} from "@nextgisweb/gui/antd";

import type { WebMapPhotoStore } from "./WebMapPhotoStore";

export function useGeometryTool(
  store: WebMapPhotoStore,
  label: string,
  errorMessage: string
) {
  const [enabled, setEnabled] = useState(false);
  const [messageApi, contextHolder] = message.useMessage();
  const { token } = theme.useToken();
  const geometries = enabled ? store.geometries : undefined;
  const signal = store.signal;

  useEffect(() => {
    if (!enabled || geometries) return;
    let active = true;
    store.loadGeometries().catch(() => {
      if (!active || signal.aborted) return;
      setEnabled(false);
      messageApi.error(errorMessage);
    });
    return () => {
      active = false;
    };
  }, [store, enabled, geometries, signal, messageApi, errorMessage]);

  const loading = enabled && !geometries;
  const control = (
    <>
      {contextHolder}
      <Flex align="center" gap="small">
        {loading ? (
          <Spin size="small" style={{ width: token.controlInteractiveSize }} />
        ) : (
          <CheckboxValue value={enabled} onChange={setEnabled} />
        )}
        <span>{label}</span>
      </Flex>
    </>
  );

  return { geometries, control };
}
