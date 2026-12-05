import { useVirtualizer } from "@tanstack/react-virtual";
import classNames from "classnames";
import { observer } from "mobx-react-lite";
import { useEffect, useMemo, useState } from "react";
import type { CSSProperties } from "react";

import { CentralLoading } from "@nextgisweb/gui/component";
import { ErrorIcon } from "@nextgisweb/gui/icon";
import { gettext } from "@nextgisweb/pyramid/i18n";

import { PhotoItem } from "./PhotoItem";
import type { Photo, PhotoLayerStore } from "./PhotoLayerStore";
import { useContentHeight } from "./hook/useContentHeight";
import { useScrollEdges } from "./hook/useScrollEdges";
import { useWheelHorizontalScroll } from "./hook/useWheelHorizontalScroll";
import { getPhotoKey } from "./util/getPhotoKey";

import PhotoIcon from "@nextgisweb/icon/material/photo";

import "./PhotoPanel.less";

export interface PhotoPanelProps {
  store: PhotoLayerStore;
  selectedKey: string | undefined;
  onSelectPhoto: (photo: Photo) => void;
  className?: string;
  style?: CSSProperties;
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
  ({
    store,
    selectedKey,
    onSelectPhoto,
    className,
    style,
  }: PhotoPanelProps) => {
    const { error, layerId, visiblePhotos } = store;

    const photoSlots = useMemo(() => {
      const byFeature = new Map<number, Photo[]>();
      for (const photo of visiblePhotos ?? []) {
        const photos = byFeature.get(photo.featureId);
        if (photos) photos.push(photo);
        else byFeature.set(photo.featureId, [photo]);
      }
      return Array.from(byFeature.values()).flatMap((photos) =>
        photos.map((photo, index) => ({ photo, index, count: photos.length }))
      );
    }, [visiblePhotos]);

    const [strip, setStrip] = useState<HTMLDivElement | null>(null);
    useWheelHorizontalScroll(strip);
    const groupHeight = Math.max(0, useContentHeight(strip) - VERTICAL_INSET);
    const groupHeader = VERTICAL_INSET + STRIP_GAP;
    const itemSize = Math.max(0, groupHeight - groupHeader - STRIP_GAP);
    const slotStep = itemSize + STRIP_GAP;
    const groupInsets = 2 * STRIP_GAP;

    const virtualizer = useVirtualizer({
      horizontal: true,
      count: photoSlots.length,
      getScrollElement: () => strip,
      estimateSize: (slot) => {
        const { index, count } = photoSlots[slot];
        return index === count - 1 ? itemSize + groupInsets : itemSize;
      },
      getItemKey: (index) => getPhotoKey(photoSlots[index].photo),
      gap: STRIP_GAP,
      paddingStart: STRIP_GAP,
      paddingEnd: STRIP_GAP,
      overscan: 3,
    });
    const trackWidth = virtualizer.getTotalSize();
    const edges = useScrollEdges(strip, trackWidth);

    useEffect(() => {
      virtualizer.measure();
    }, [virtualizer, itemSize]);

    const [previewKey, setPreviewKey] = useState<string>();

    useEffect(() => {
      store.activate();
      return () => store.deactivate();
    }, [store]);

    const placeholder = error
      ? placeholders.error
      : visiblePhotos?.length === 0
        ? placeholders.empty
        : undefined;

    const virtualItems = virtualizer.getVirtualItems();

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
            "--group-padding": `${STRIP_GAP}px`,
            "--group-header": `${groupHeader}px`,
          } as CSSProperties
        }
      >
        {placeholder ? (
          <div className="placeholder">
            <placeholder.Icon />
            <span>{placeholder.message}</span>
          </div>
        ) : !visiblePhotos ? (
          <div className="loading">
            <CentralLoading />
          </div>
        ) : (
          <div ref={setStrip} className="strip">
            <div className="track" style={{ width: trackWidth }}>
              {virtualItems.map((item, position) => {
                const { photo, index, count } = photoSlots[item.index];
                if (position !== 0 && index !== 0) return null;
                return (
                  <div
                    key={photo.featureId}
                    className="group"
                    style={{
                      left: item.start - index * slotStep,
                      width: count * slotStep - STRIP_GAP + groupInsets,
                      height: groupHeight,
                    }}
                  >
                    <div className="group-label" title={photo.featureLabel}>
                      {photo.featureLabel}
                    </div>
                  </div>
                );
              })}
              {virtualItems.map((v) => {
                const p = photoSlots[v.index].photo;
                const key = v.key as string;
                return (
                  <div
                    key={key}
                    className="cell"
                    style={{
                      left: v.start + STRIP_GAP,
                      width: itemSize,
                      height: itemSize,
                    }}
                  >
                    <PhotoItem
                      layerId={layerId}
                      photo={p}
                      selected={key === selectedKey}
                      onSelect={() => onSelectPhoto(p)}
                      previewOpen={previewKey === key}
                      onPreviewOpenChange={(open) =>
                        setPreviewKey(open ? key : undefined)
                      }
                    />
                  </div>
                );
              })}
            </div>
          </div>
        )}
      </div>
    );
  }
);

PhotoPanel.displayName = "PhotoPanel";
