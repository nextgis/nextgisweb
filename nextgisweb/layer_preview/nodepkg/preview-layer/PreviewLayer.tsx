import { useEffect, useMemo, useState } from "react";
import type { CSSProperties, ReactNode } from "react";

import { LoadingWrapper } from "@nextgisweb/gui/component";
import type { Extent } from "@nextgisweb/layer/type/api";
import { useRoute } from "@nextgisweb/pyramid/hook";
import { useRouteGet } from "@nextgisweb/pyramid/hook/useRouteGet";
import type { CompositeRead } from "@nextgisweb/resource/type/api";
import type { LayerSymbols } from "@nextgisweb/webmap/compat/type";
import { NGWLayer, URLLayer } from "@nextgisweb/webmap/map-component";
import type { LayerType } from "@nextgisweb/webmap/map-component";
import { OpacityControl } from "@nextgisweb/webmap/map-component/control/OpacityControl";
import { PreviewMap } from "@nextgisweb/webmap/preview-map";

import { extentInterfaces, mvtInterfaces } from "../constant";

import { PreviewStyleLayer } from "./PreviewStyleLayer";

function PreviewResourceLayer({
  resourceId,
  layerType,
  resource,
  opacity,
}: {
  resourceId: number;
  layerType: LayerType;
  resource?: CompositeRead;
  opacity: number;
}) {
  const [styleId, setStyleId] = useState(resourceId);
  const [selections, setSelections] = useState<Record<number, LayerSymbols>>(
    {}
  );
  const selection = selections[styleId];
  const activeLayerType = styleId === resourceId ? layerType : "image";

  const changeSymbols = (symbols: LayerSymbols) => {
    setSelections((previous) => ({ ...previous, [styleId]: symbols }));
  };

  return (
    <NGWLayer
      resourceId={styleId}
      layerType={activeLayerType}
      layerOptions={{
        title: resource?.resource.display_name,
        geometryType: resource?.feature_layer?.geometry_type,
        symbols: selection,
      }}
      zIndex={1}
      opacity={opacity}
    >
      {resource && (
        <PreviewStyleLayer
          resource={resource.resource}
          onStyleChange={layerType === "MVT" ? setStyleId : undefined}
          onSymbolsChange={
            activeLayerType === "image" ? changeSymbols : undefined
          }
        />
      )}
    </NGWLayer>
  );
}

export function PreviewLayer({
  style,
  children,
  resourceId: id,
}: {
  style?: CSSProperties;
  children?: ReactNode;
  resourceId: number;
}) {
  const { data: resData, isLoading: isResLoading } = useRouteGet(
    "resource.item",
    { id }
  );

  let layerType: LayerType = "image";
  const basemap = resData?.basemap_layer;
  const isBasemapResource = Boolean(basemap);

  if (resData) {
    const interfaces = resData.resource.interfaces;
    if (interfaces.some((iface) => mvtInterfaces.includes(iface))) {
      layerType = "MVT";
    } else if (resData.raster_layer) {
      layerType = "geotiff";
    }
  }

  const { route: extentRoute } = useRoute("layer.extent", { id });
  const [extentData, setExtentData] = useState<Extent>();
  const [isExtentLoading, setIsExtentLoading] = useState(true);
  const [opacity, setOpacity] = useState(100);

  useEffect(() => {
    const loadExtent = async () => {
      if (resData) {
        if (
          resData.resource.interfaces.some((iface) =>
            extentInterfaces.includes(iface)
          )
        ) {
          try {
            const data = await extentRoute.get();
            setExtentData(data);
          } catch {
            // ignore
          }
        }
        setIsExtentLoading(false);
      }
    };
    loadExtent();
  }, [extentRoute, resData]);

  const padding = useMemo(() => [20, 20, 20, 20], []);
  const mapExtent = useMemo(
    () =>
      extentData?.extent
        ? {
            extent: extentData.extent,
            srs: { id: 4326 },
            padding,
          }
        : undefined,
    [extentData, padding]
  );

  if (isResLoading || isExtentLoading) {
    return <LoadingWrapper />;
  }
  return (
    <div style={{ position: "relative", height: "75vh", ...style }}>
      <PreviewMap
        mapExtent={mapExtent}
        style={{ height: "100%" }}
        basemap={!isBasemapResource}
      >
        <OpacityControl
          value={opacity}
          position="top-right"
          onChange={setOpacity}
        />
        {basemap?.url ? (
          <URLLayer
            type={basemap.type}
            url={basemap.url}
            opacity={opacity}
            copyrightText={basemap.copyright_text}
            copyrightUrl={basemap.copyright_url}
            layerOptions={{ minZoom: basemap.z_min ?? undefined }}
            sourceOptions={{
              projection: `EPSG:${basemap.epsg}`,
              maxZoom: basemap.z_max ?? undefined,
            }}
          />
        ) : (
          <PreviewResourceLayer
            key={id}
            resourceId={id}
            resource={resData}
            layerType={layerType}
            opacity={opacity}
          />
        )}
        {children}
      </PreviewMap>
    </div>
  );
}
