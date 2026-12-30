import classNames from "classnames";
import type { CSSProperties } from "react";

import { AttachmentPreviewGroup } from "@nextgisweb/feature-attachment/image-thumbnail/component/AttachmentPreviewGroup";
import { getFeatureImage } from "@nextgisweb/feature-attachment/image-thumbnail/util/getFeatureImage";

import { PhotoItem } from "./PhotoItem";
import type { PhotoFeature as PhotoFeatureData } from "./PhotoLayerStore";

import "./PhotoFeature.less";

interface PhotoFeatureProps {
  layerId: number;
  feature: PhotoFeatureData;
  tracked: boolean;
  style: CSSProperties;
  onFeatureHover?: (featureId: number | null) => void;
}

export function PhotoFeature({
  layerId,
  feature,
  tracked,
  style,
  onFeatureHover,
}: PhotoFeatureProps) {
  const { id: featureId, photos } = feature;
  const items = photos.map((photo) => ({
    src: getFeatureImage({ featureId, attachment: photo, resourceId: layerId })
      .url,
    alt: photo.name,
  }));

  return (
    <div
      className={classNames("ngw-webmap-photo-feature", {
        single: photos.length === 1,
        tracked,
      })}
      style={style}
      onMouseEnter={() => onFeatureHover?.(featureId)}
      onMouseLeave={() => onFeatureHover?.(null)}
    >
      <div className="photos">
        <AttachmentPreviewGroup
          resourceId={layerId}
          featureId={featureId}
          attachments={photos}
          items={items}
        >
          {photos.map((photo) => (
            <PhotoItem
              key={photo.id}
              layerId={layerId}
              featureId={featureId}
              photo={photo}
            />
          ))}
        </AttachmentPreviewGroup>
      </div>
    </div>
  );
}
