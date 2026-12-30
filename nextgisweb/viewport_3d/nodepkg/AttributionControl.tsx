import { observer } from "mobx-react-lite";

import { useMapContext } from "@nextgisweb/webmap/map-component/context/useMapContext";
import { MapControl } from "@nextgisweb/webmap/map-component/control/MapControl";
import type { MapControlProps } from "@nextgisweb/webmap/map-component/control/MapControl";

import { Attributions } from "./Attributions";
import type { Attribution } from "./Attributions";
import settings from "./client-settings";

export default observer(function AttributionControl(props: MapControlProps) {
  const { mapStore } = useMapContext();
  const basemap = mapStore.basemapConfigs.find(
    (item) => item.name === mapStore.baseLayer?.name
  );
  const items: Attribution[] = [];
  if (basemap?.copyrightText) {
    items.push({ text: basemap.copyrightText, url: basemap.copyrightUrl });
  }
  if (settings.terrain?.copyright_text) {
    const { copyright_text: text, copyright_url: url } = settings.terrain;
    items.push({ text, url });
  }
  if (!items.length) return null;
  return (
    <MapControl {...props} className="ol-attribution">
      <Attributions items={items} />
    </MapControl>
  );
});
