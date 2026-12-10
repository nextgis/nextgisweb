/** @testentry react */
import { useRef, useState } from "react";
import type { ReactNode } from "react";

import { Radio } from "@nextgisweb/gui/antd";

import { ScrollArea, ScrollBar, useScrollBar } from "./index";

function TableRow({ number }: { number?: number }) {
  const isHeader = number === undefined;
  const cellStyle = {
    width: 160,
    padding: "6px 8px",
    fontWeight: isHeader ? 600 : undefined,
  };

  return (
    <div style={{ display: "flex", width: "max-content" }}>
      {[1, 2, 3, 4].map((column) => (
        <div key={column} style={cellStyle}>
          {isHeader ? `Column ${column}` : `Cell ${number}.${column}`}
        </div>
      ))}
    </div>
  );
}

function TableRows() {
  return Array.from({ length: 24 }, (_, index) => (
    <TableRow key={index} number={index + 1} />
  ));
}

function ScrollBarExample({ customScrollbars }: { customScrollbars: boolean }) {
  const headerRef = useRef<HTMLDivElement>(null);
  const [viewport, setViewport] = useState<HTMLElement | null>(null);
  const [content, setContent] = useState<HTMLElement | null>(null);
  const { viewportCls, vertical, horizontal } = useScrollBar(
    customScrollbars ? viewport : null,
    content
  );

  return (
    <div style={{ border: "1px solid var(--divider-color)" }}>
      <div
        ref={headerRef}
        style={{
          overflow: "hidden",
          borderBottom: "1px solid var(--divider-color)",
        }}
      >
        <TableRow />
      </div>
      <div style={{ position: "relative" }}>
        <div
          ref={setViewport}
          className={customScrollbars ? viewportCls : undefined}
          style={{ maxHeight: 240, overflow: "auto" }}
          tabIndex={0}
          onScroll={(event) => {
            if (headerRef.current) {
              headerRef.current.scrollLeft = event.currentTarget.scrollLeft;
            }
          }}
        >
          <div ref={setContent} style={{ width: "max-content" }}>
            <TableRows />
          </div>
        </div>
        {customScrollbars && (
          <>
            <ScrollBar {...vertical} showScrollBar={true} />
            <ScrollBar {...horizontal} showScrollBar={true} />
          </>
        )}
      </div>
    </div>
  );
}

function ExpandableList() {
  return (
    <div style={{ padding: 8 }}>
      {[1, 2, 3].map((group) => (
        <details key={group} open>
          <summary>Group {group}</summary>
          <ul>
            {Array.from({ length: 16 }, (_, index) => (
              <li key={index}>Item {index + 1}</li>
            ))}
          </ul>
        </details>
      ))}
    </div>
  );
}

function ScrollAreaExample({
  customScrollbars,
  direction,
  children,
}: {
  customScrollbars: boolean;
  direction: "vertical" | "both";
  children: ReactNode;
}) {
  const style = {
    height: 280,
    border: "1px solid var(--divider-color)",
  };

  if (customScrollbars) {
    return (
      <ScrollArea direction={direction} style={style}>
        {children}
      </ScrollArea>
    );
  }

  return (
    <div
      style={{
        ...style,
        overflowX: direction === "both" ? "auto" : "hidden",
        overflowY: "auto",
      }}
    >
      {children}
    </div>
  );
}

export default function ScrollTestEntry() {
  const [customScrollbars, setCustomScrollbars] = useState(true);
  const sectionStyle = { flex: "0 1 360px", minWidth: 0 };

  return (
    <>
      <Radio.Group
        optionType="button"
        buttonStyle="outline"
        value={customScrollbars ? "custom" : "native"}
        onChange={(event) =>
          setCustomScrollbars(event.target.value === "custom")
        }
        options={[
          { label: "Custom", value: "custom" },
          { label: "Native", value: "native" },
        ]}
      />
      <div style={{ display: "flex", alignItems: "flex-end", gap: 32 }}>
        <section style={sectionStyle}>
          <h1>useScrollBar</h1>
          <ScrollBarExample customScrollbars={customScrollbars} />
        </section>
        <section style={sectionStyle}>
          <h1>ScrollArea</h1>
          <ScrollAreaExample
            customScrollbars={customScrollbars}
            direction="vertical"
          >
            <ExpandableList />
          </ScrollAreaExample>
        </section>
        <div style={sectionStyle}>
          <ScrollAreaExample
            customScrollbars={customScrollbars}
            direction="both"
          >
            <TableRows />
          </ScrollAreaExample>
        </div>
      </div>
    </>
  );
}
