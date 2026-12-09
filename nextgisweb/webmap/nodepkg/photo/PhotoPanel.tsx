import { useVirtualizer } from "@tanstack/react-virtual";
import classNames from "classnames";
import { observer } from "mobx-react-lite";
import { useEffect, useMemo, useState } from "react";
import type { CSSProperties } from "react";

import { AttachmentPreviewGroup } from "@nextgisweb/feature-attachment/image-thumbnail/component/AttachmentPreviewGroup";
import { getFeatureImage } from "@nextgisweb/feature-attachment/image-thumbnail/util/getFeatureImage";
import { Typography } from "@nextgisweb/gui/antd";
import { CentralLoading } from "@nextgisweb/gui/component";
import { ErrorIcon } from "@nextgisweb/gui/icon";
import { gettext } from "@nextgisweb/pyramid/i18n";

import { PhotoItem } from "./PhotoItem";
import { getPhotoKey } from "./PhotoLayerStore";
import type { Photo, PhotoLayerStore } from "./PhotoLayerStore";
import { useContentHeight } from "./hook/useContentHeight";
import { useScrollEdges } from "./hook/useScrollEdges";
import { useWheelHorizontalScroll } from "./hook/useWheelHorizontalScroll";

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

    const { byFeature, photoKeys, slotsByKey } = useMemo(() => {
      const byFeature = new Map<number, Photo[]>();
      for (const photo of visiblePhotos ?? []) {
        const photos = byFeature.get(photo.featureId);
        if (photos) photos.push(photo);
        else byFeature.set(photo.featureId, [photo]);
      }
      const slotsByKey = new Map(
        Array.from(byFeature.values()).flatMap((photos) =>
          photos.map((photo, position) => [
            getPhotoKey(photo),
            { photo, position, count: photos.length },
          ])
        )
      );
      return {
        byFeature,
        photoKeys: Array.from(slotsByKey.keys()),
        slotsByKey,
      };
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
      count: photoKeys.length,
      getScrollElement: () => strip,
      estimateSize: (index) => {
        const slot = slotsByKey.get(photoKeys[index]);
        return slot && slot.position === slot.count - 1
          ? itemSize + groupInsets
          : itemSize;
      },
      getItemKey: (index) => photoKeys[index],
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

    useEffect(() => {
      store.activate();
      return () => store.deactivate();
    }, [store]);

    const placeholder = error
      ? placeholders.error
      : visiblePhotos?.length === 0
        ? placeholders.empty
        : undefined;

    const visibleSlots = virtualizer
      .getVirtualItems()
      .flatMap(({ key, start }) => {
        if (typeof key !== "string") return [];
        const slot = slotsByKey.get(key);
        return slot ? [{ ...slot, key, start }] : [];
      });
    const groups = new Map<number, typeof visibleSlots>();
    for (const slot of visibleSlots) {
      const { featureId } = slot.photo;
      const group = groups.get(featureId);
      if (group) group.push(slot);
      else groups.set(featureId, [slot]);
    }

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
              {Array.from(groups, ([featureId, [first]]) => {
                const { photo, position, count, start } = first;
                return (
                  <div
                    key={featureId}
                    className="group"
                    style={{
                      left: start - position * slotStep,
                      width: count * slotStep - STRIP_GAP + groupInsets,
                      height: groupHeight,
                    }}
                  >
                    <Typography.Text
                      className="group-label"
                      ellipsis
                      title={photo.featureLabel}
                    >
                      {photo.featureLabel}
                    </Typography.Text>
                  </div>
                );
              })}
              {Array.from(groups, ([featureId, slots]) => {
                const photos = byFeature.get(featureId);
                if (!photos) return null;
                const items = photos.map((photo) => ({
                  src: getFeatureImage({ ...photo, resourceId: layerId }).url,
                  alt: photo.attachment.name,
                }));
                return (
                  <AttachmentPreviewGroup
                    key={featureId}
                    resourceId={layerId}
                    featureId={featureId}
                    attachments={photos.map(({ attachment }) => ({
                      ...attachment,
                      description: attachment.name,
                    }))}
                    items={items}
                  >
                    {slots.map(({ key, photo, start }) => (
                      <div
                        key={key}
                        className="cell"
                        style={{
                          left: start + STRIP_GAP,
                          width: itemSize,
                          height: itemSize,
                        }}
                      >
                        <PhotoItem
                          layerId={layerId}
                          photo={photo}
                          selected={key === selectedKey}
                          onSelect={() => onSelectPhoto(photo)}
                        />
                      </div>
                    ))}
                  </AttachmentPreviewGroup>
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
