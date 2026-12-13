import type { FeatureGridStore } from "@nextgisweb/feature-layer/feature-grid/FeatureGridStore";

class FeatureGridRegistry {
  private readonly stores = new Set<FeatureGridStore>();

  register(store: FeatureGridStore): () => void {
    this.stores.add(store);
    return () => {
      this.stores.delete(store);
    };
  }

  refresh({
    layerId,
    resetQuery,
  }: {
    layerId?: number;
    resetQuery?: boolean;
  }): void {
    for (const store of this.stores) {
      if (layerId !== undefined && store.id !== layerId) continue;
      if (resetQuery) {
        store.setQueryParams(null);
      }
      store.bumpVersion();
    }
  }
}

export function featureGridInjection() {
  return new FeatureGridRegistry();
}
