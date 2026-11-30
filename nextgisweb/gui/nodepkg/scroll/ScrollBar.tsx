import RcScrollBar from "@rc-component/virtual-list/es/ScrollBar";
import type {
  ScrollBarProps as RcScrollBarProps,
  ScrollBarRef,
} from "@rc-component/virtual-list/es/ScrollBar";
import { noop } from "lodash-es";
import type { Ref } from "react";

export type { ScrollBarRef };

export type ScrollBarProps = Pick<
  RcScrollBarProps,
  | "scrollOffset"
  | "scrollRange"
  | "containerSize"
  | "onScroll"
  | "horizontal"
  | "showScrollBar"
  | "style"
  | "thumbStyle"
> & {
  rtl?: boolean;
  ref?: Ref<ScrollBarRef>;
};

export function ScrollBar({
  containerSize,
  scrollRange,
  rtl = false,
  showScrollBar = "optional",
  ...props
}: ScrollBarProps) {
  if (containerSize <= 1 || scrollRange <= containerSize || !showScrollBar) {
    return null;
  }

  const spinSize = Math.min(
    containerSize - 1,
    Math.max(20, Math.floor((containerSize / scrollRange) * containerSize))
  );

  return (
    <RcScrollBar
      key={String(showScrollBar)}
      {...props}
      prefixCls="ngw-gui"
      containerSize={containerSize}
      scrollRange={scrollRange}
      spinSize={spinSize}
      rtl={rtl}
      showScrollBar={showScrollBar}
      onStartMove={noop}
      onStopMove={noop}
    />
  );
}
