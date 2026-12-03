import { observer } from "mobx-react-lite";
import { isValidElement } from "react";

import { Checkbox, ConfigProvider, useToken } from "@nextgisweb/gui/antd";

import type { LayerSymbols } from "../compat/type";
import type { LayerLegendSymbol } from "../layer-adapter/CoreLayer";
import type { TreeLayerStore } from "../store/tree-store/TreeItemStore";
import { getLegendSymbolRender } from "../utils/symbolsIntervals";

import "./Legend.less";

interface LegendProps {
  nodeData: TreeLayerStore;
  checkable: boolean;
}

interface LegendSymbolsProps {
  symbols: readonly LayerLegendSymbol[];
  opacity?: number | null;
  selection?: LayerSymbols;
  onSymbolToggle?: (index: number, enabled: boolean) => void;
}

interface LegendSymbolProps extends Pick<
  LegendSymbolsProps,
  "opacity" | "onSymbolToggle"
> {
  render: boolean | null;
  symbol: LayerLegendSymbol;
}

const LegendSymbol = observer(
  ({ render, symbol, opacity, onSymbolToggle }: LegendSymbolProps) => {
    let checkbox;
    if (onSymbolToggle) {
      checkbox =
        render !== null ? (
          <Checkbox
            style={{ width: "16px" }}
            checked={render}
            onChange={(e) => onSymbolToggle(symbol.index, e.target.checked)}
            onClick={(evt) => evt.stopPropagation()}
          />
        ) : (
          <div style={{ flex: "0 0 16px" }} />
        );
    }

    return (
      <div className="legend-symbol" title={symbol.display_name}>
        {checkbox}
        {isValidElement(symbol.icon) ? (
          <span
            className="legend-react-icon"
            style={{ opacity: opacity ?? undefined }}
          >
            {symbol.icon}
          </span>
        ) : (
          <img
            width={20}
            height={20}
            src={"data:image/png;base64," + symbol.icon.data}
            style={{ opacity: opacity ?? undefined }}
          />
        )}
        <div className="legend-title">{symbol.display_name}</div>
      </div>
    );
  }
);

LegendSymbol.displayName = "LegendSymbol";

export const LegendSymbols = observer(
  ({ symbols, opacity, selection, onSymbolToggle }: LegendSymbolsProps) => {
    const { token } = useToken();
    const getRender = getLegendSymbolRender(selection);
    const blockClassName = onSymbolToggle ? "checkable" : "uncheckable";
    return (
      <div className={`legend-block ${blockClassName}`}>
        <ConfigProvider
          theme={{
            components: {
              Checkbox: {
                colorPrimary: token.colorWhite,
                colorPrimaryHover: token.colorWhite,
                colorWhite: token.colorPrimary,
              },
            },
          }}
        >
          {symbols.map((symbol) => (
            <LegendSymbol
              key={symbol.index}
              render={getRender(symbol)}
              symbol={symbol}
              opacity={opacity}
              onSymbolToggle={onSymbolToggle}
            />
          ))}
        </ConfigProvider>
      </div>
    );
  }
);

LegendSymbols.displayName = "LegendSymbols";

export const Legend = observer(({ nodeData, checkable }: LegendProps) => {
  const { legendInfo, symbols: selection, opacity } = nodeData;

  if (!legendInfo.open || !legendInfo.symbols) {
    return null;
  }

  return (
    <LegendSymbols
      symbols={
        checkable
          ? legendInfo.symbols
          : legendInfo.symbols.filter(getLegendSymbolRender(selection))
      }
      selection={checkable ? selection : undefined}
      opacity={opacity}
      onSymbolToggle={checkable ? nodeData.setLayerLegendSymbol : undefined}
    />
  );
});

Legend.displayName = "Legend";
