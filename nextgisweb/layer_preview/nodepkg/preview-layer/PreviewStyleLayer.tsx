import { use, useEffect, useState } from "react";

import { Popover, Select, Spin } from "@nextgisweb/gui/antd";
import { gettext } from "@nextgisweb/pyramid/i18n";
import type { ResourceRead } from "@nextgisweb/resource/type/api";
import type { LayerSymbols } from "@nextgisweb/webmap/compat/type";
import type {
  CoreLayer,
  LayerLegendSymbol,
} from "@nextgisweb/webmap/layer-adapter/CoreLayer";
import { LegendSymbols } from "@nextgisweb/webmap/layers-tree/Legend";
import { ButtonControl } from "@nextgisweb/webmap/map-component";
import { NGWLayerContext } from "@nextgisweb/webmap/map-component/context/NGWLayerContext";
import { updateLegendSymbolSelection } from "@nextgisweb/webmap/utils/symbolsIntervals";

import { useStyleOptions } from "./useStyleOptions";

import LegendIcon from "@nextgisweb/icon/material/view_list/outline";

const msgStyleSymbols = gettext("Style symbols");
const msgVectorLayerStyle = gettext("Vector layer style");

function useLayerLegend(getLegend: CoreLayer["getLegend"], open: boolean) {
  const [legend, setLegend] = useState<{
    getLegend: NonNullable<CoreLayer["getLegend"]>;
    symbols: readonly LayerLegendSymbol[];
  }>();
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!open || !getLegend) {
      setLoading(false);
      return;
    }

    const controller = new AbortController();
    const { signal } = controller;
    setLoading(true);
    getLegend({ iconSize: 20, signal })
      .then((symbols) => {
        if (!signal.aborted) {
          setLegend({ getLegend, symbols });
        }
      })
      .catch((error) => {
        if (!signal.aborted) {
          console.error(error);
        }
      })
      .finally(() => {
        if (!signal.aborted) {
          setLoading(false);
        }
      });
    return () => controller.abort();
  }, [getLegend, open]);

  const symbols =
    legend && legend.getLegend === getLegend ? legend.symbols : undefined;
  return { symbols, loading };
}

export function PreviewStyleLayer({
  resource,
  onSymbolsChange,
  onStyleChange,
}: {
  resource: ResourceRead;
  onSymbolsChange?: (symbols: LayerSymbols) => void;
  onStyleChange?: (styleId: number) => void;
}) {
  const context = use(NGWLayerContext);
  if (!context) {
    throw new Error("PreviewStyleLayer requires an NGWLayer parent");
  }
  const {
    opacity = 100,
    symbols: selection,
    resourceId: styleId,
    getLegend,
  } = context;
  const [open, setOpen] = useState(false);
  const {
    styles,
    loading: stylesLoading,
    ensureStyleOptions,
  } = useStyleOptions(resource.id);
  const { symbols, loading: legendLoading } = useLayerLegend(getLegend, open);
  const showStyleOptions =
    !!onStyleChange && (styles ? styles.length > 0 : resource.children);
  const styleOptions = [
    { value: resource.id, label: msgVectorLayerStyle },
    ...(styles?.length ? styles : []),
  ];

  let legend;
  if (symbols?.length) {
    const [symbol] = symbols;
    const legendSymbols =
      symbols.length === 1 && !symbol.display_name
        ? [{ ...symbol, display_name: resource.display_name }]
        : symbols;
    const toggle =
      onSymbolsChange && symbols.length > 1
        ? (index: number, checked: boolean) =>
            onSymbolsChange(
              updateLegendSymbolSelection(symbols, selection, index, checked)
            )
        : undefined;
    legend = (
      <LegendSymbols
        symbols={legendSymbols}
        selection={selection}
        opacity={opacity / 100}
        onSymbolToggle={toggle}
      />
    );
  } else if (legendLoading) {
    legend = <Spin size="small" />;
  }

  const showControl = showStyleOptions || !!getLegend;

  return (
    showControl && (
      <Popover
        placement="bottomRight"
        trigger="click"
        onOpenChange={setOpen}
        content={
          <div
            style={{
              display: "flex",
              flexDirection: "column",
              gap: 8,
              width: "min(260px, 65vw)",
              maxHeight: "min(60dvh, 480px)",
            }}
          >
            {showStyleOptions && (
              <Select
                value={styleId}
                onChange={onStyleChange}
                onOpenChange={(open) => {
                  if (open) {
                    void ensureStyleOptions();
                  }
                }}
                loading={stylesLoading}
                getPopupContainer={(trigger) =>
                  trigger.parentElement ?? document.body
                }
                options={styleOptions}
              />
            )}
            {legend && (
              <div
                style={{ minHeight: 0, maxHeight: "40vh", overflowY: "auto" }}
              >
                {legend}
              </div>
            )}
          </div>
        }
      >
        <ButtonControl position="top-right" order={1} title={msgStyleSymbols}>
          <LegendIcon />
        </ButtonControl>
      </Popover>
    )
  );
}
