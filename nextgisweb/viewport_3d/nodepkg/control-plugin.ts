/** @plugin */
import { lazy } from "react";

import { gettext } from "@nextgisweb/pyramid/i18n";
import { mapControlRegistry } from "@nextgisweb/webmap/display/component/map-panel/registry";

import settings from "./client-settings";
import { adapterPlugin } from "./plugin";

const MapModeControlLazy = lazy(
  () => import("@nextgisweb/webmap/map-component/control/MapModeControl")
);

mapControlRegistry(COMP_ID, {
  key: "map_mode",
  order: 20,
  label: gettext("3D mode"),
  position: "top-left",
  showOnPreview: settings.showOnPreview,
  isEnabled: ({ map, display }) =>
    map.mapMode === adapterPlugin.key ||
    (display
      ? (adapterPlugin.isEnabled?.(display.config) ?? true)
      : map.canUseMapAdapter(adapterPlugin)),
  getProps: () => ({ adapterPlugin }),
  previewPosition: "top-right",
  embeddedShowMode: "customize",
  component: MapModeControlLazy,
});

mapControlRegistry(COMP_ID, {
  key: "viewport_3d_attribution",
  isEnabled: ({ map }) => map.mapMode === adapterPlugin.key,
  order: 30,
  position: { inside: "attribution-toolbar" },
  showOnPreview: true,
  embeddedShowMode: "always",
  component: lazy(() => import("./AttributionControl")),
});
