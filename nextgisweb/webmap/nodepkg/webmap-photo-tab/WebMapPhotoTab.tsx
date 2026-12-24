import { useMemo } from "react";

import type { PhotoLayerStore } from "@nextgisweb/webmap/photo/PhotoLayerStore";

import { useDisplayContext } from "../display/context";

import { WebMapPhoto } from "./WebMapPhoto";
import { WebMapPhotoStore } from "./WebMapPhotoStore";

export interface WebMapPhotoTabProps {
  store: PhotoLayerStore;
}

export function WebMapPhotoTab({ store }: WebMapPhotoTabProps) {
  const { display } = useDisplayContext();
  const srs = display.map.displaySrsId;
  const photoStore = useMemo(
    () => new WebMapPhotoStore(store, srs),
    [store, srs]
  );

  return <WebMapPhoto store={photoStore} />;
}
