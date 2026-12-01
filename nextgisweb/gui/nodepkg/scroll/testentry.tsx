/** @testentry react */
import { debounce, noop } from "lodash-es";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";

import { FeatureTableRows } from "@nextgisweb/feature-layer/feature-grid/FeatureTableRows";
import { HeaderCols } from "@nextgisweb/feature-layer/feature-grid/component/HeaderCols";
import { HeaderHandles } from "@nextgisweb/feature-layer/feature-grid/component/HeaderHandles";
import {
  $FID,
  KEY_FIELD_ID,
} from "@nextgisweb/feature-layer/feature-grid/constant";
import type {
  EffectiveWidths,
  FeatureAttrs,
  FeatureLayerFieldCol,
} from "@nextgisweb/feature-layer/feature-grid/type";
import { scrollbarWidth } from "@nextgisweb/feature-layer/feature-grid/util/scrollbarWidth";
import { useThemeVariables } from "@nextgisweb/gui/hook";
import { assert } from "@nextgisweb/jsrealm/error";
import LayersTree from "@nextgisweb/webmap/layers-tree";
import { TreeStore } from "@nextgisweb/webmap/store/tree-store/TreeStore";
import type {
  LayerItemConfig,
  RootItemConfig,
} from "@nextgisweb/webmap/type/api";

import { ScrollArea, ScrollBar, useScrollbar } from "./index";

import "@nextgisweb/feature-layer/feature-grid/FeatureTable.less";
import "./HideScrollbar.less";

const columns = [
  { id: KEY_FIELD_ID, display_name: "#" },
  { id: 1, keyname: "name", display_name: "Name" },
  { id: 2, keyname: "geometry", display_name: "Geometry" },
  { id: 3, keyname: "district", display_name: "District" },
  { id: 4, keyname: "status", display_name: "Status" },
].map<FeatureLayerFieldCol>((column) => ({
  ...column,
  datatype: column.id === KEY_FIELD_ID ? "INTEGER" : "STRING",
  grid_aggregation: null,
  flex: column.id === KEY_FIELD_ID ? "0 0 6em" : "5 5 8em",
}));

const data: FeatureAttrs[] = Array.from({ length: 24 }, (_, index) => {
  const id = index + 1;
  return {
    [$FID]: id,
    __rowIndex: index,
    name: `Survey point ${id}`,
    geometry: "Point",
    district: `District ${(index % 4) + 1}`,
    status: index % 3 === 0 ? "Draft" : "Published",
  };
});

const rowMinHeight = 27;
const virtualItems = data.map((_, index) => ({
  key: index,
  index,
  start: index * rowMinHeight,
  end: (index + 1) * rowMinHeight,
  size: rowMinHeight,
  lane: 0,
}));

const layersTreeRoot: RootItemConfig = {
  type: "root",
  id: 0,
  key: 0,
  label: "",
  title: "",
  children: [
    ["Транспорт", "Остановки"],
    ["Гидрография", "Водоёмы"],
    ["Застройка", "Здания"],
  ].map(([title, layerTitle], groupIndex) => {
    const groupId = groupIndex + 1;

    return {
      type: "group",
      id: groupId,
      key: groupId,
      label: title,
      title,
      expanded: true,
      exclusive: false,
      visibility: true,
      plugin: {},
      children: Array.from({ length: 8 }, (_, layerIndex): LayerItemConfig => {
        const id = groupId * 100 + layerIndex;
        const title = `${layerTitle} - район ${layerIndex + 1}`;

        return {
          type: "layer",
          id,
          key: id,
          label: title,
          title,
          layerId: id,
          styleId: id,
          visibility: true,
          filterable: false,
          identifiable: false,
          identification: null,
          opacity: null,
          minScaleDenom: null,
          maxScaleDenom: null,
          drawOrderPosition: null,
          legendInfo: { visible: "collapse", has_legend: false },
          adapter: "@nextgisweb/webmap/tile-adapter",
          plugin: {},
        };
      }),
    };
  }),
};

function FeatureTableExample({ mode }: { mode: "before" | "after" }) {
  const customScrollbars = mode === "after";
  const tbodyRef = useRef<HTMLDivElement>(null);
  const theadRef = useRef<HTMLDivElement>(null);
  const columnRef = useRef<Record<number, HTMLDivElement>>({});

  // <ScrollBar>
  const contentRef = useRef<HTMLDivElement>(null);
  const { vertical, horizontal, refresh } = useScrollbar(tbodyRef, contentRef);
  // </ScrollBar>

  const [tableWidth, setTableWidth] = useState(0);
  const [effectiveWidths, setEffectiveWidths] = useState<EffectiveWidths>({});
  const [userDefinedWidths, setUserDefinedWidths] = useState<
    Record<string, number>
  >({});
  const scrollBarSize = useMemo(
    () => (customScrollbars ? 0 : scrollbarWidth()),
    [customScrollbars]
  );

  useLayoutEffect(() => {
    const tbodyRefElement = tbodyRef.current;
    assert(tbodyRefElement);
    const updateTableWidth = () => {
      setTableWidth(tbodyRefElement.offsetWidth);
    };
    const debouncedUpdate = debounce(updateTableWidth, 100);
    const tableResizeObserver = new ResizeObserver(debouncedUpdate);
    tableResizeObserver.observe(tbodyRefElement);
    return () => {
      tableResizeObserver.disconnect();
    };
  }, []);

  useLayoutEffect(() => {
    const newEffectiveWidths: EffectiveWidths = {};
    for (const { id } of columns) {
      newEffectiveWidths[id] =
        columnRef.current[id].getBoundingClientRect().width;
    }
    setEffectiveWidths(newEffectiveWidths);
  }, [tableWidth, userDefinedWidths, scrollBarSize]);

  // <ScrollBar>
  useEffect(() => {
    if (customScrollbars) refresh();
  }, [customScrollbars, effectiveWidths, refresh]);
  // </ScrollBar>

  const themeVariables = useThemeVariables({
    "color-container": "colorBgContainer",
    "color-alter": "colorFillAlter",
    "color-secondary": "colorFillSecondary",
    "color-border": "colorBorderSecondary",
    "border-radius": "borderRadius",
  });

  return (
    <div
      className="ngw-feature-layer-feature-table"
      style={{
        ...themeVariables,
        height: 280,
        maxWidth: 640,
      }}
    >
      <div ref={theadRef} className="thead">
        <div className="tr">
          <HeaderCols
            columns={columns}
            userDefinedWidths={userDefinedWidths}
            toggleSorting={noop}
            columnRef={columnRef}
            scrollBarSize={scrollBarSize}
          />
        </div>
        <HeaderHandles
          columns={columns}
          effectiveWidths={effectiveWidths}
          setUserDefinedWidths={setUserDefinedWidths}
        />
      </div>
      {/* <ScrollBar> */}
      <div
        style={{
          position: "relative",
          display: "flex",
          flexDirection: "column",
          flex: 1,
          minHeight: 0,
        }}
      >
        <div
          ref={tbodyRef}
          className={
            customScrollbars
              ? "tbody-scroller hide-scrollbar" // <ScrollBar/>
              : "tbody-scroller"
          }
          onScroll={() => {
            if (theadRef.current && tbodyRef.current) {
              theadRef.current.scrollLeft = tbodyRef.current.scrollLeft;
            }
          }}
        >
          <div
            className="tbody"
            ref={contentRef} // <ScrollBar/>
            style={{ height: data.length * rowMinHeight }}
          >
            <FeatureTableRows
              {...{
                resourceId: 0,
                effectiveWidths,
                virtualItems,
                rowMinHeight,
                selectedIds: [],
                columns,
                data,
                loadingCol: () => "",
                measureElement: noop,
                setSelectedIds: noop,
              }}
            />
          </div>
        </div>
        {/* <ScrollBar> */}
        {customScrollbars && (
          <>
            <ScrollBar {...vertical} showScrollBar={true} />
            <ScrollBar {...horizontal} showScrollBar={true} />
          </>
        )}
        {/* </ScrollBar> */}
      </div>
      {/* </ScrollBar> */}
    </div>
  );
}

function LayersTreeExample({ mode }: { mode: "before" | "after" }) {
  const [store] = useState(() => new TreeStore(layersTreeRoot));
  const style = {
    height: 280,
    maxWidth: 360,
    border: "1px solid var(--divider-color)",
  };
  const tree = (
    <LayersTree
      store={store}
      draggable={false}
      showLegend={false}
      showDropdown={false}
    />
  );

  if (mode === "after") {
    return (
      <ScrollArea orientation="vertical" style={style}>
        {tree}
      </ScrollArea>
    );
  }

  return <div style={{ ...style, overflowY: "auto" }}>{tree}</div>;
}

export default function ScrollTestEntry() {
  return (
    <>
      <h1>Внедрение напрямую</h1>
      <div>
        <h2>Было</h2>
        <FeatureTableExample mode="before" />
      </div>
      <div style={{ marginTop: "32px" }}>
        <h2>Стало</h2>
        <FeatureTableExample mode="after" />
      </div>
      <section style={{ marginTop: "32px" }}>
        <h1>Внедрение через ScrollArea</h1>
        <div>
          <h2>Было</h2>
          <LayersTreeExample mode="before" />
        </div>
        <div style={{ marginTop: "32px" }}>
          <h2>Стало</h2>
          <LayersTreeExample mode="after" />
        </div>
      </section>
    </>
  );
}
