import { clamp, isEqual } from "lodash-es";
import { useCallback, useEffect, useRef, useState } from "react";

import type { ScrollBarProps, ScrollBarRef } from "./ScrollBar";

import "./useScrollBar.less";

const emptyMetrics = {
  clientHeight: 0,
  clientWidth: 0,
  scrollHeight: 0,
  scrollWidth: 0,
  scrollTop: 0,
  scrollLeft: 0,
  rtl: false,
};

export function useScrollBar(
  viewport: HTMLElement | null,
  content: HTMLElement | null
): {
  viewportCls: string;
  vertical: ScrollBarProps;
  horizontal: ScrollBarProps;
  refresh: () => void;
  delayHidden: () => void;
} {
  const [metrics, setMetrics] = useState(emptyMetrics);
  const verticalRef = useRef<ScrollBarRef>(null);
  const horizontalRef = useRef<ScrollBarRef>(null);

  const refresh = useCallback(() => {
    if (!viewport) return;

    const { clientHeight, clientWidth, scrollHeight, scrollWidth } = viewport;
    const rtl = getComputedStyle(viewport).direction === "rtl";
    const scrollLeft = rtl ? -viewport.scrollLeft : viewport.scrollLeft;
    const maxScrollLeft = scrollWidth - clientWidth;

    const next = {
      clientHeight,
      clientWidth,
      scrollHeight,
      scrollWidth,
      scrollTop: clamp(viewport.scrollTop, 0, scrollHeight - clientHeight),
      scrollLeft: clamp(scrollLeft, 0, maxScrollLeft),
      rtl,
    };

    setMetrics((previous) => (isEqual(previous, next) ? previous : next));
  }, [viewport]);

  const delayHidden = useCallback(() => {
    if (verticalRef.current) verticalRef.current.delayHidden();
    if (horizontalRef.current) horizontalRef.current.delayHidden();
  }, []);

  useEffect(() => {
    if (!viewport) return;

    const observer = new ResizeObserver(refresh);
    observer.observe(viewport);
    if (content) observer.observe(content);

    viewport.addEventListener("scroll", refresh, { passive: true });
    viewport.addEventListener("mouseenter", delayHidden, { passive: true });
    viewport.addEventListener("mousemove", delayHidden, { passive: true });

    refresh();

    return () => {
      observer.disconnect();
      viewport.removeEventListener("scroll", refresh);
      viewport.removeEventListener("mouseenter", delayHidden);
      viewport.removeEventListener("mousemove", delayHidden);
    };
  }, [viewport, content, refresh, delayHidden]);

  return {
    viewportCls: "ngw-gui-scroll-hide-native-scrollbar",
    vertical: {
      ref: verticalRef,
      containerSize: metrics.clientHeight,
      scrollRange: metrics.scrollHeight,
      scrollOffset: metrics.scrollTop,
      rtl: metrics.rtl,
      onScroll(offset) {
        if (viewport) viewport.scrollTop = offset;
      },
    },
    horizontal: {
      ref: horizontalRef,
      horizontal: true,
      containerSize: metrics.clientWidth,
      scrollRange: metrics.scrollWidth,
      scrollOffset: metrics.scrollLeft,
      rtl: metrics.rtl,
      onScroll(offset) {
        if (viewport) viewport.scrollLeft = metrics.rtl ? -offset : offset;
      },
    },
    refresh,
    delayHidden,
  };
}
