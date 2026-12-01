import { isEqual } from "lodash-es";
import { useCallback, useEffect, useState } from "react";
import type { RefObject } from "react";

import type { ScrollBarProps } from "./ScrollBar";

const emptyMetrics = {
  clientHeight: 0,
  clientWidth: 0,
  scrollHeight: 0,
  scrollWidth: 0,
  scrollTop: 0,
  scrollLeft: 0,
  rtl: false,
};

export function useScrollbar(
  viewportRef: RefObject<HTMLElement | null>,
  contentRef?: RefObject<HTMLElement | null>
): {
  vertical: ScrollBarProps;
  horizontal: ScrollBarProps;
  refresh: () => void;
} {
  const [viewport, setViewport] = useState<HTMLElement | null>(null);
  const [content, setContent] = useState<HTMLElement | null>(null);
  const [metrics, setMetrics] = useState(emptyMetrics);

  useEffect(() => {
    const nextViewport = viewportRef.current;
    const nextContent = contentRef?.current ?? null;
    if (viewport !== nextViewport || content !== nextContent) {
      setViewport(nextViewport);
      setContent(nextContent);
    }
  }, [viewportRef, contentRef, viewport, content]);

  const refresh = useCallback(() => {
    const viewport = viewportRef.current;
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
      scrollTop: Math.max(
        0,
        Math.min(viewport.scrollTop, scrollHeight - clientHeight)
      ),
      scrollLeft: Math.max(0, Math.min(scrollLeft, maxScrollLeft)),
      rtl,
    };

    setMetrics((previous) => (isEqual(previous, next) ? previous : next));
  }, [viewportRef]);

  useEffect(() => {
    if (!viewport) return;

    const observer = new ResizeObserver(refresh);
    observer.observe(viewport);
    if (content) observer.observe(content);

    viewport.addEventListener("scroll", refresh, { passive: true });
    refresh();

    return () => {
      observer.disconnect();
      viewport.removeEventListener("scroll", refresh);
    };
  }, [viewport, content, refresh]);

  return {
    vertical: {
      containerSize: metrics.clientHeight,
      scrollRange: metrics.scrollHeight,
      scrollOffset: metrics.scrollTop,
      rtl: metrics.rtl,
      onScroll(offset) {
        if (viewport) viewport.scrollTop = offset;
      },
    },
    horizontal: {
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
  };
}
