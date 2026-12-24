export type FeatureChange =
  | {
      type: "update";
      featureId: number;
      geometryChanged: boolean;
      geometryOnly?: boolean;
    }
  | { type: "delete"; featureIds: number[] }
  | { type: "reset"; geometryChanged?: boolean; geometryOnly?: boolean };

type FeatureChangeListener = (
  resourceId: number,
  change: FeatureChange
) => void;

const listeners = new Set<FeatureChangeListener>();

export function onFeatureChange(listener: FeatureChangeListener) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function notifyFeatureChange(resourceId: number, change: FeatureChange) {
  for (const listener of listeners) {
    try {
      listener(resourceId, change);
    } catch (error) {
      reportError(error);
    }
  }
}
