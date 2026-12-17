import { action, computed, observableRef } from "mobx";

import type { FeatureAttachment } from "@nextgisweb/feature-attachment/type";
import type { FeatureChange } from "@nextgisweb/feature-layer/feature-changes";
import type { FeatureItem } from "@nextgisweb/feature-layer/type";
import { route } from "@nextgisweb/pyramid/api";
import { ServerResponseError } from "@nextgisweb/pyramid/api/error";
import { resourceAttrItem } from "@nextgisweb/resource/api/resource-attr";

const photoQuery = {
  geom: false,
  fields: [],
  label: true,
  extensions: ["attachment"],
};

export interface Photo {
  featureId: number;
  featureLabel: string;
  attachment: FeatureAttachment;
}

export function getPhotoKey(photo: Photo) {
  return `${photo.featureId}:${photo.attachment.id}`;
}

function getPhotosFromFeature(feature: FeatureItem): Photo[] {
  const attachments = feature.extensions.attachment as
    | FeatureAttachment[]
    | null;
  if (!attachments) return [];
  const featureLabel = feature.label || `#${feature.id}`;
  return attachments
    .filter((attachment) => attachment.is_image)
    .map((attachment) => ({ featureId: feature.id, featureLabel, attachment }));
}

export type PhotoTransform = (photos: Photo[]) => Photo[];

export interface PhotoLayerStoreOptions {
  layerId: number;
  hasPhotos?: boolean;
}

export class PhotoLayerStore {
  readonly layerId: number;

  @observableRef accessor photos: Photo[] | undefined = undefined;
  @observableRef accessor knownHasPhotos: boolean | undefined = undefined;
  @observableRef accessor isLoading = false;
  @observableRef accessor error: unknown = undefined;
  @observableRef accessor transforms: ReadonlyMap<string, PhotoTransform> =
    new Map();

  private loadController?: AbortController;
  private featureControllers = new Map<number, AbortController>();
  private activeCount = 0;
  private hasPendingChanges = false;

  constructor({ layerId, hasPhotos }: PhotoLayerStoreOptions) {
    this.layerId = layerId;
    this.knownHasPhotos = hasPhotos;
  }

  @computed
  get hasPhotos(): boolean | undefined {
    return this.photos ? this.photos.length > 0 : this.knownHasPhotos;
  }

  @computed
  get visiblePhotos(): Photo[] | undefined {
    const { photos } = this;
    if (!photos) return undefined;
    let result = photos;
    for (const transform of this.transforms.values()) {
      result = transform(result);
    }
    return result;
  }

  @action
  setTransform(key: string, transform: PhotoTransform | undefined) {
    const next = new Map(this.transforms);
    if (transform) {
      next.set(key, transform);
    } else {
      next.delete(key);
    }
    this.transforms = next;
  }

  private refresh() {
    this.hasPendingChanges = true;
    this.load();
  }

  @action
  private async load() {
    this.loadController?.abort();
    this.abortFeaturePhotoRequests();
    const ctrl = new AbortController();
    this.loadController = ctrl;
    const { signal } = ctrl;

    const active = this.activeCount > 0;
    this.setLoading(active);
    try {
      if (!active) {
        this.knownHasPhotos = this.hasPhotos;
        this.photos = undefined;
        const item = await resourceAttrItem({
          resource: this.layerId,
          attributes: [["feature_attachment.has_images"]],
          signal,
        });
        if (!signal.aborted) {
          this.setKnownHasPhotos(!!item?.get("feature_attachment.has_images"));
        }
        return;
      }

      const features = await route(
        "feature_layer.feature.collection",
        this.layerId
      ).get<FeatureItem[]>({
        query: photoQuery,
        signal,
      });
      if (signal.aborted) return;
      this.setPhotos(features.flatMap(getPhotosFromFeature));
    } catch (err) {
      if (signal.aborted) return;
      if (active) {
        this.setError(err);
      } else {
        reportError(err);
      }
    } finally {
      if (this.loadController === ctrl) {
        this.loadController = undefined;
        this.setLoading(false);
      }
    }
  }

  @action
  applyChanges(change: FeatureChange) {
    if (change.type !== "delete" && change.geometryOnly) return;

    if (this.photos && !this.loadController) {
      if (change.type === "delete") {
        const removed = new Set(change.featureIds);
        for (const id of removed) this.featureControllers.get(id)?.abort();
        this.photos = this.photos.filter(
          (photo) => !removed.has(photo.featureId)
        );
        return;
      }
      if (this.activeCount && change.type === "update") {
        this.reloadFeaturePhotos(change.featureId);
        return;
      }
    }

    this.refresh();
  }

  private async reloadFeaturePhotos(featureId: number) {
    this.featureControllers.get(featureId)?.abort();
    const ctrl = new AbortController();
    this.featureControllers.set(featureId, ctrl);
    const { signal } = ctrl;

    try {
      const feature = await route("feature_layer.feature.item", {
        id: this.layerId,
        fid: featureId,
      }).get<FeatureItem>({
        query: photoQuery,
        signal,
      });
      if (signal.aborted) return;
      this.replaceFeaturePhotos(featureId, getPhotosFromFeature(feature));
    } catch (err) {
      if (signal.aborted) return;
      if (err instanceof ServerResponseError && err.status_code === 404) {
        this.replaceFeaturePhotos(featureId, []);
      } else if (this.photos) {
        this.refresh();
      }
    } finally {
      if (this.featureControllers.get(featureId) === ctrl) {
        this.featureControllers.delete(featureId);
      }
    }
  }

  activate() {
    this.activeCount++;
    if (!this.photos) this.load();
  }

  deactivate() {
    this.activeCount = Math.max(0, this.activeCount - 1);
    if (this.activeCount) return;

    if (this.hasPendingChanges || this.featureControllers.size) {
      this.refresh();
    } else {
      this.loadController?.abort();
    }
  }

  private abortFeaturePhotoRequests() {
    this.featureControllers.forEach((ctrl) => ctrl.abort());
    this.featureControllers.clear();
  }

  @action
  private replaceFeaturePhotos(featureId: number, featurePhotos: Photo[]) {
    if (!this.photos) return;
    const rest = this.photos.filter((p) => p.featureId !== featureId);
    const index = rest.findIndex((p) => p.featureId > featureId);
    const at = index === -1 ? rest.length : index;
    this.photos = [...rest.slice(0, at), ...featurePhotos, ...rest.slice(at)];
  }

  @action
  private setKnownHasPhotos(value: boolean) {
    this.hasPendingChanges = false;
    this.knownHasPhotos = value;
  }

  @action
  private setPhotos(photos: Photo[]) {
    this.hasPendingChanges = false;
    this.photos = photos;
  }

  @action
  private setLoading(value: boolean) {
    this.isLoading = value;
    if (value) this.error = undefined;
  }

  @action
  private setError(err: unknown) {
    this.error = err;
  }
}
