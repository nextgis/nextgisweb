import { route } from "@nextgisweb/pyramid/api";
import type { RouteQuery } from "@nextgisweb/pyramid/api/type";

import type { FeatureItem } from "../type";

import { notifyFeatureChange, onFeatureChange } from "./FeatureChanges";
import type { FeatureChange } from "./FeatureChanges";

const item = "feature_layer.feature.item";
const collection = "feature_layer.feature.collection";

type FeatureInput = Partial<Pick<FeatureItem, "fields" | "extensions">> & {
  geom?: string | null;
};

type PatchItem = FeatureInput & { id?: number; delete?: boolean };
type WriteQuery = RouteQuery<typeof collection, "patch">;

function isGeometryOnly(feature: PatchItem) {
  return (
    feature.geom !== undefined &&
    !feature.delete &&
    Object.keys(feature.fields ?? {}).length === 0 &&
    Object.values(feature.extensions ?? {}).every(
      (value) => value === undefined
    )
  );
}

export class FeatureLayerState {
  constructor(readonly resourceId: number) {}

  subscribe(listener: (change: FeatureChange) => void) {
    return onFeatureChange((id, change) => {
      if (id === this.resourceId) {
        listener(change);
      }
    });
  }

  async create(json: FeatureInput, query?: WriteQuery) {
    const result = await route(collection, this.resourceId).post({
      json,
      query,
    });
    notifyFeatureChange(this.resourceId, {
      type: "update",
      featureId: result.id,
      geometryChanged: true,
      geometryOnly: isGeometryOnly(json),
    });
    return result;
  }

  async update(fid: number, json: FeatureInput, query?: WriteQuery) {
    const result = await route(item, this.resourceId, fid).put({ json, query });
    notifyFeatureChange(this.resourceId, {
      type: "update",
      featureId: fid,
      geometryChanged: json.geom !== undefined,
      geometryOnly: isGeometryOnly(json),
    });
    return result;
  }

  async patch(json: PatchItem[], query?: WriteQuery) {
    if (!json.length) return [];

    const result = await route(collection, this.resourceId).patch({
      json,
      query,
    });
    if (json.every((f) => f.delete && f.id !== undefined)) {
      notifyFeatureChange(this.resourceId, {
        type: "delete",
        featureIds: result.map((f) => f.id),
      });
    } else if (json.length === 1 && result.length === 1) {
      notifyFeatureChange(this.resourceId, {
        type: "update",
        featureId: result[0].id,
        geometryChanged: json[0].id === undefined || json[0].geom !== undefined,
        geometryOnly: isGeometryOnly(json[0]),
      });
    } else {
      notifyFeatureChange(this.resourceId, {
        type: "reset",
        geometryOnly: json.every(isGeometryOnly),
      });
    }
    return result;
  }

  async delete(ids: number | number[]) {
    const featureIds = Array.isArray(ids) ? ids : [ids];
    if (!featureIds.length) return [];

    const result = await route(collection, this.resourceId).delete({
      json: featureIds.map((id) => ({ id })),
    });
    notifyFeatureChange(this.resourceId, { type: "delete", featureIds });
    return result;
  }
}

export function getFeatureLayer(resourceId: number) {
  return new FeatureLayerState(resourceId);
}
