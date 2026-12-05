import classNames from "classnames";
import { useMemo, useState } from "react";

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
  onOpenPreview: () => void;
}

export function PhotoItem({
  layerId,
  photo,
  selected,
  onSelect,
  onOpenPreview,
}: PhotoItemProps) {
  const { featureId, attachment } = photo;
  const [failedSrc, setFailedSrc] = useState<string>();

  const src = useMemo(
    () =>
      route("feature_attachment.image", {
        id: layerId,
        fid: featureId,
        aid: attachment.id,
      }).url({
        query: { size: `${PHOTO_SIZE}x${PHOTO_SIZE}` },
      }),
    [layerId, featureId, attachment.id]
  );

  return (
    <div
      className={classNames("ngw-webmap-photo-item", { selected })}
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
          title={attachment.description}
          width="100%"
          height="100%"
          loading="lazy"
          draggable={false}
          preview={false}
          style={{ objectFit: "contain", color: "transparent" }}
          placeholder={
            <div className="placeholder">
              <PhotoIcon />
            </div>
          }
          onError={() => setFailedSrc(src)}
        />
      )}
      <button
        type="button"
        className="open"
        title={msgOpen}
        aria-label={msgOpen}
        onClick={(event) => {
          event.stopPropagation();
          onOpenPreview();
        }}
      >
        <OpenIcon />
      </button>
    </div>
  );
}
