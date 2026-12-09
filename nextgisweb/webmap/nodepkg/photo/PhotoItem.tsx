import classNames from "classnames";
import { use, useMemo, useState } from "react";

import { AttachmentPreviewContext } from "@nextgisweb/feature-attachment/image-thumbnail/component/AttachmentPreviewGroup";
import { Image } from "@nextgisweb/gui/antd";
import { ErrorIcon } from "@nextgisweb/gui/icon";
import { route } from "@nextgisweb/pyramid/api";
import { gettext } from "@nextgisweb/pyramid/i18n";

import type { Photo } from "./PhotoLayerStore";

import OpenIcon from "@nextgisweb/icon/material/open_in_new";
import PhotoIcon from "@nextgisweb/icon/material/photo";

const PHOTO_SIZE = 480;

const msgOpen = gettext("Open");

export interface PhotoItemProps {
  layerId: number;
  photo: Photo;
  selected: boolean;
  onSelect: () => void;
}

export function PhotoItem({
  layerId,
  photo,
  selected,
  onSelect,
}: PhotoItemProps) {
  const { featureId, attachment } = photo;
  const [failedSrc, setFailedSrc] = useState<string>();
  const preview = use(AttachmentPreviewContext);

  const { src, previewSrc } = useMemo(() => {
    const image = route("feature_attachment.image", {
      id: layerId,
      fid: featureId,
      aid: attachment.id,
    });
    return {
      src: image.url({
        query: { size: `${PHOTO_SIZE}x${PHOTO_SIZE}` },
      }),
      previewSrc: image.url(),
    };
  }, [layerId, featureId, attachment.id]);

  return (
    <div
      className={classNames("ngw-webmap-photo-item", { selected })}
      title={attachment.description}
      onClick={onSelect}
    >
      {failedSrc === src ? (
        <div className="placeholder">
          <ErrorIcon />
        </div>
      ) : (
        <Image
          src={src}
          alt={attachment.name}
          aria-label={msgOpen}
          width="100%"
          height="100%"
          loading="lazy"
          draggable={false}
          preview={{ src: previewSrc, cover: <OpenIcon /> }}
          classNames={{ root: "preview-trigger", cover: "open" }}
          style={{ objectFit: "contain", color: "transparent" }}
          placeholder={
            <div className="placeholder">
              <PhotoIcon />
            </div>
          }
          onError={() => setFailedSrc(src)}
          onClick={(event) => {
            event.stopPropagation();
            preview?.onThumbnailClick?.(attachment);
          }}
        />
      )}
    </div>
  );
}
