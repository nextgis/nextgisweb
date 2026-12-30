import { useVirtualizer } from "@tanstack/react-virtual";
import classNames from "classnames";
import { observer } from "mobx-react-lite";
import { useEffect, useLayoutEffect, useState } from "react";
import type { CSSProperties } from "react";

import { CentralLoading } from "@nextgisweb/gui/component";
import { ErrorIcon } from "@nextgisweb/gui/icon";
import { gettext } from "@nextgisweb/pyramid/i18n";
import { useLayout } from "@nextgisweb/pyramid/layout/useLayout";

import { PhotoFeature } from "./PhotoFeature";
import type { PhotoLayerStore } from "./PhotoLayerStore";
import { useContentHeight } from "./hook/useContentHeight";
import { useScrollEdges } from "./hook/useScrollEdges";
import { useWheelHorizontalScroll } from "./hook/useWheelHorizontalScroll";

import PhotoIcon from "@nextgisweb/icon/material/photo";

import "./PhotoPanel.less";

export interface PhotoPanelProps {
  store: PhotoLayerStore;
  className?: string;
  style?: CSSProperties;
  onFeatureHover?: (featureId: number | null) => void;
}

const STRIP_GAP = 8;
const VERTICAL_INSET = 18;

const placeholders = {
  empty: {
    Icon: PhotoIcon,
    message: gettext("No photos to display"),
  },
  error: {
    Icon: ErrorIcon,
    message: gettext("Failed to load photos"),
  },
};

export const PhotoPanel = observer(
  ({ store, className, style, onFeatureHover }: PhotoPanelProps) => {
    const { isMobile } = useLayout();
    const { error, visibleFeatures } = store;
    const features = visibleFeatures ?? [];

    const [strip, setStrip] = useState<HTMLDivElement | null>(null);
    useWheelHorizontalScroll(strip);
    const featureHeight = Math.max(0, useContentHeight(strip) - VERTICAL_INSET);
    const itemSize = Math.max(0, featureHeight - 2 * STRIP_GAP);

    const virtualizer = useVirtualizer({
      horizontal: true,
      count: features.length,
      getScrollElement: () => strip,
      estimateSize: (index) => {
        const count = features[index].photos.length;
        return count === 1
          ? featureHeight
          : count * (itemSize + STRIP_GAP) + STRIP_GAP;
      },
      getItemKey: (index) => features[index].id,
      gap: STRIP_GAP,
      paddingStart: STRIP_GAP,
      paddingEnd: STRIP_GAP,
      overscan: 3,
    });
    const virtualItems = virtualizer.getVirtualItems();
    const trackOnScroll = isMobile && !!onFeatureHover;
    const [trackedId, setTrackedId] = useState<number | null>(null);
    const markerX = Math.min(
      STRIP_GAP + featureHeight / 2,
      (virtualizer.scrollRect?.width ?? 0) / 2
    );
    let trackWidth = virtualizer.getTotalSize();
    if (trackOnScroll && features.length > 1) {
      const lastWidth = virtualizer.options.estimateSize(features.length - 1);
      trackWidth += Math.max(
        0,
        (virtualizer.scrollRect?.width ?? 0) - lastWidth - 2 * STRIP_GAP
      );
    }
    const edges = useScrollEdges(strip, trackWidth);

    useLayoutEffect(() => {
      virtualizer.measure();
    }, [virtualizer, featureHeight, visibleFeatures]);

    useLayoutEffect(() => {
      if (!trackOnScroll || !strip || !markerX) {
        setTrackedId(null);
        return;
      }
      const update = () => {
        const offset = strip.scrollLeft + markerX + STRIP_GAP / 2;
        const item = virtualizer.getVirtualItemForOffset(offset);
        setTrackedId(typeof item?.key === "number" ? item.key : null);
      };
      update();
      strip.addEventListener("scroll", update);
      return () => strip.removeEventListener("scroll", update);
    }, [
      strip,
      markerX,
      virtualizer,
      featureHeight,
      trackOnScroll,
      visibleFeatures,
    ]);

    useEffect(() => {
      if (!trackOnScroll) return;
      onFeatureHover(trackedId);
      return () => onFeatureHover(null);
    }, [trackOnScroll, trackedId, onFeatureHover]);

    useEffect(() => {
      store.activate();
      return () => store.deactivate();
    }, [store]);

    const placeholder = error
      ? placeholders.error
      : visibleFeatures?.length === 0
        ? placeholders.empty
        : undefined;

    return (
      <div
        className={classNames("ngw-webmap-photo-panel", className, {
          "shadow-start": edges.start,
          "shadow-end": edges.end,
        })}
        style={
          {
            ...style,
            "--scrollbar-reserve": `${VERTICAL_INSET}px`,
            "--feature-padding": `${STRIP_GAP}px`,
            "--feature-height": `${featureHeight}px`,
            "--photo-size": `${itemSize}px`,
          } as CSSProperties
        }
      >
        {trackOnScroll && strip && markerX > 0 && (
          <div className="marker" style={{ left: markerX }} aria-hidden />
        )}
        {placeholder ? (
          <div className="placeholder">
            <placeholder.Icon />
            <span>{placeholder.message}</span>
          </div>
        ) : !visibleFeatures ? (
          <div className="loading">
            <CentralLoading />
          </div>
        ) : (
          <div ref={setStrip} className="strip">
            <div
              className="track"
              style={{ width: trackWidth }}
              onPointerMove={(e) => {
                if (!strip || e.pointerType !== "mouse" || e.buttons !== 1)
                  return;
                e.currentTarget.setPointerCapture(e.pointerId);
                strip.scrollLeft -= e.movementX;
              }}
            >
              {virtualItems.map(({ key, index, start, size }) => (
                <PhotoFeature
                  key={key}
                  layerId={store.layerId}
                  feature={features[index]}
                  tracked={trackOnScroll && key === trackedId}
                  style={{ left: start, width: size, height: featureHeight }}
                  onFeatureHover={isMobile ? undefined : onFeatureHover}
                />
              ))}
            </div>
          </div>
        )}
      </div>
    );
  }
);

PhotoPanel.displayName = "PhotoPanel";
