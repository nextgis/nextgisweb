import classNames from "classnames";
import { useRef } from "react";
import type { CSSProperties, PropsWithChildren } from "react";

import { ScrollBar } from "./ScrollBar";
import { useScrollbar } from "./useScrollbar";

import "./HideScrollbar.less";
import "./ScrollArea.less";

export type ScrollAreaProps = PropsWithChildren<{
  orientation?: "vertical" | "horizontal";
  className?: string;
  style?: CSSProperties;
}>;

export function ScrollArea({
  children,
  orientation,
  className,
  style,
}: ScrollAreaProps) {
  const viewportRef = useRef<HTMLDivElement>(null);
  const contentRef = useRef<HTMLDivElement>(null);
  const { vertical, horizontal } = useScrollbar(viewportRef, contentRef);

  const allowVertical = orientation !== "horizontal";
  const allowHorizontal = orientation !== "vertical";

  return (
    <div
      className={classNames("ngw-gui-scroll-area", className)}
      data-orientation={orientation}
      style={style}
    >
      <div
        className="ngw-gui-scroll-area-viewport hide-scrollbar"
        ref={viewportRef}
      >
        <div className="ngw-gui-scroll-area-content" ref={contentRef}>
          {children}
        </div>
      </div>
      {allowVertical && <ScrollBar {...vertical} />}
      {allowHorizontal && <ScrollBar {...horizontal} />}
    </div>
  );
}
