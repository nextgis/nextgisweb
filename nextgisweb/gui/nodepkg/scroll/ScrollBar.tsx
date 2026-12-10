import RcScrollBar from "@rc-component/virtual-list/es/ScrollBar";
import { noop } from "lodash-es";
import type { ComponentProps } from "react";

import { useThemeVariables } from "../hook";

import "./ScrollBar.less";

export type { ScrollBarRef } from "@rc-component/virtual-list/es/ScrollBar";

const prefixCls = "ngw-gui-scroll";

export type ScrollBarProps = Pick<
  ComponentProps<typeof RcScrollBar>,
  | "containerSize"
  | "horizontal"
  | "onScroll"
  | "ref"
  | "rtl"
  | "scrollOffset"
  | "scrollRange"
  | "showScrollBar"
>;

export function ScrollBar({
  containerSize,
  scrollRange,
  showScrollBar = "optional",
  ...props
}: ScrollBarProps) {
  const themeVariables = useThemeVariables({
    "theme-color-text-tertiary": "colorTextTertiary",
    "theme-color-text-quaternary": "colorTextQuaternary",
  });

  if (containerSize <= 1 || scrollRange <= containerSize || !showScrollBar) {
    return null;
  }

  const spinSize = Math.min(
    containerSize - 1,
    Math.max(20, Math.floor((containerSize / scrollRange) * containerSize))
  );

  return (
    <RcScrollBar
      key={String(showScrollBar)} // Force remount when showScrollBar changes
      style={themeVariables}
      {...props}
      prefixCls={prefixCls}
      thumbStyle={{ background: undefined }}
      containerSize={containerSize}
      scrollRange={scrollRange}
      spinSize={spinSize}
      showScrollBar={showScrollBar}
      onStartMove={noop}
      onStopMove={noop}
    />
  );
}
