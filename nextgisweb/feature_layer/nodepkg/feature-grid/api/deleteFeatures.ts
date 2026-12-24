import { getFeatureLayer } from "../../feature-changes";

export interface DeleteFeaturesOptions {
  resourceId: number;
  featureIds: number[];
}

export interface DeleteFeatureOptions {
  resourceId: number;
  featureId: number;
}

export async function deleteFeatures({
  resourceId,
  featureIds,
}: DeleteFeaturesOptions): Promise<unknown> {
  return getFeatureLayer(resourceId).delete(featureIds);
}

export function deleteFeature({
  resourceId,
  featureId,
}: DeleteFeatureOptions): Promise<unknown> {
  return getFeatureLayer(resourceId).delete(featureId);
}
