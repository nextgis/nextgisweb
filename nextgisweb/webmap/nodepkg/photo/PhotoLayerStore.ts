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
  extensions: ["attachment"],
};

export interface PhotoFeature {
  id: number;
  photos: FeatureAttachment[];
}

function getPhotoFeature(feature: FeatureItem): PhotoFeature | undefined {
  const attachments = feature.extensions.attachment as
    | FeatureAttachment[]
    | null;
  const photos = attachments?.filter((attachment) => attachment.is_image);
  if (!photos?.length) return;
  return {
    id: feature.id,
    photos,
  };
}

export type PhotoTransform = (features: PhotoFeature[]) => PhotoFeature[];

export interface PhotoLayerStoreOptions {
  layerId: number;
}

export class PhotoLayerStore {
  readonly layerId: number;

  @observableRef accessor features: PhotoFeature[] | undefined = undefined;
  @observableRef accessor knownHasPhotos: boolean | undefined = undefined;
  @observableRef accessor isLoading = false;
  @observableRef accessor error: unknown = undefined;
  @observableRef accessor transforms: ReadonlyMap<string, PhotoTransform> =
    new Map();

  private loadController?: AbortController;
  private featureControllers = new Map<number, AbortController>();
  private activeCount = 0;
  private hasPendingChanges = false;

  constructor({ layerId }: PhotoLayerStoreOptions) {
    this.layerId = layerId;
  }

  @computed
  get hasPhotos(): boolean | undefined {
    return this.features ? this.features.length > 0 : this.knownHasPhotos;
  }

  async ensureHasPhotos(): Promise<void> {
    if (this.hasPhotos === undefined || this.hasPendingChanges) {
      await this.load();
    }
  }

  @computed
  get visibleFeatures(): PhotoFeature[] | undefined {
    const { features } = this;
    if (!features) return undefined;
    let result = features;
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
    this.abortFeatureRequests();
    const ctrl = new AbortController();
    this.loadController = ctrl;
    const { signal } = ctrl;

    const active = this.activeCount > 0;
    this.setLoading(active);
    try {
      if (!active) {
        this.knownHasPhotos = this.hasPhotos;
        this.features = undefined;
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
      this.setFeatures(
        features.map(getPhotoFeature).filter((feature) => feature !== undefined)
      );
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

    if (this.features && !this.loadController) {
      if (change.type === "delete") {
        const removed = new Set(change.featureIds);
        for (const id of removed) this.featureControllers.get(id)?.abort();
        this.features = this.features.filter(
          (feature) => !removed.has(feature.id)
        );
        return;
      }
      if (this.activeCount && change.type === "update") {
        this.reloadFeature(change.featureId);
        return;
      }
    }

    this.refresh();
  }

  private async reloadFeature(featureId: number) {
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
      this.replaceFeature(featureId, getPhotoFeature(feature));
    } catch (err) {
      if (signal.aborted) return;
      if (err instanceof ServerResponseError && err.status_code === 404) {
        this.replaceFeature(featureId, undefined);
      } else if (this.features) {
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
    if (!this.features) this.load();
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

  private abortFeatureRequests() {
    this.featureControllers.forEach((ctrl) => ctrl.abort());
    this.featureControllers.clear();
  }

  @action
  private replaceFeature(featureId: number, feature: PhotoFeature | undefined) {
    if (!this.features) return;
    const rest = this.features.filter((f) => f.id !== featureId);
    if (feature) {
      const index = rest.findIndex((f) => f.id > featureId);
      rest.splice(index === -1 ? rest.length : index, 0, feature);
    }
    this.features = rest;
  }

  @action
  private setKnownHasPhotos(value: boolean) {
    this.hasPendingChanges = false;
    this.knownHasPhotos = value;
  }

  @action
  private setFeatures(features: PhotoFeature[]) {
    this.hasPendingChanges = false;
    this.features = features;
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
