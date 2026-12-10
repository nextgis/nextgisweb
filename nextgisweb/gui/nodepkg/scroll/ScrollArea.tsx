import classNames from "classnames";
import { useState } from "react";
import type { ComponentProps } from "react";

import { ScrollBar } from "./ScrollBar";
import { useScrollBar } from "./useScrollBar";

import "./ScrollArea.less";

export interface ScrollAreaProps extends ComponentProps<"div"> {
  direction?: "both" | "vertical" | "horizontal";
}

const prefixCls = "ngw-gui-scroll-area";

export function ScrollArea({
  direction = "both",
  className,
  children,
  ...props
}: ScrollAreaProps) {
  const [viewport, setViewport] = useState<HTMLElement | null>(null);
  const [content, setContent] = useState<HTMLElement | null>(null);
  const { viewportCls, vertical, horizontal } = useScrollBar(viewport, content);

  const isVertical = direction === "vertical" || direction === "both";
  const isHorizontal = direction === "horizontal" || direction === "both";

  return (
    <div
      className={classNames(className, prefixCls, {
        [prefixCls + "-vertical"]: direction === "vertical",
        [prefixCls + "-horizontal"]: direction === "horizontal",
      })}
      {...props}
    >
      <div
        ref={setViewport}
        className={classNames(`${prefixCls}-viewport`, viewportCls)}
      >
        <div ref={setContent} className={`${prefixCls}-content`}>
          {children}
        </div>
      </div>
      {isVertical && <ScrollBar {...vertical} />}
      {isHorizontal && <ScrollBar {...horizontal} />}
    </div>
  );
}
