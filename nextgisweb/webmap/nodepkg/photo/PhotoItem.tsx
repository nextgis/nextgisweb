import { use, useMemo, useState } from "react";

import { AttachmentPreviewContext } from "@nextgisweb/feature-attachment/image-thumbnail/component/AttachmentPreviewGroup";
import type { FeatureAttachment } from "@nextgisweb/feature-attachment/type";
import { Image } from "@nextgisweb/gui/antd";
import { ErrorIcon } from "@nextgisweb/gui/icon";
import { route } from "@nextgisweb/pyramid/api";
import { gettext } from "@nextgisweb/pyramid/i18n";

import PhotoIcon from "@nextgisweb/icon/material/photo";
import VisibilityIcon from "@nextgisweb/icon/material/visibility";

import "./PhotoItem.less";

const PHOTO_SIZE = 480;

const msgOpen = gettext("Open");

export interface PhotoItemProps {
  layerId: number;
  featureId: number;
  photo: FeatureAttachment;
}

export function PhotoItem({ layerId, featureId, photo }: PhotoItemProps) {
  const [failedSrc, setFailedSrc] = useState<string>();
  const preview = use(AttachmentPreviewContext);

  const { src, previewSrc } = useMemo(() => {
    const image = route("feature_attachment.image", {
      id: layerId,
      fid: featureId,
      aid: photo.id,
    });
    return {
      src: image.url({
        query: { size: `${PHOTO_SIZE}x${PHOTO_SIZE}` },
      }),
      previewSrc: image.url(),
    };
  }, [layerId, featureId, photo.id]);

  return (
    <div className="ngw-webmap-photo-item" title={photo.description}>
      {failedSrc === src ? (
        <div className="placeholder">
          <ErrorIcon />
        </div>
      ) : (
        <Image
          src={src}
          alt={photo.name}
          aria-label={msgOpen}
          loading="lazy"
          draggable={false}
          preview={{ src: previewSrc, cover: <VisibilityIcon /> }}
          classNames={{ root: "preview", image: "image", cover: "cover" }}
          placeholder={
            <div className="placeholder">
              <PhotoIcon />
            </div>
          }
          onError={() => setFailedSrc(src)}
          onClick={() => preview?.onThumbnailClick?.(photo)}
        />
      )}
    </div>
  );
}
