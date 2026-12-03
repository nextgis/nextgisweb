import { createContext } from "react";

import type { LayerSymbols } from "../../compat/type";
import type { CoreLayer } from "../../layer-adapter/CoreLayer";

export interface NGWLayerContextValue {
  layer: CoreLayer | null;
  resourceId: number;
  opacity?: number;
  symbols?: LayerSymbols;
  getLegend?: CoreLayer["getLegend"];
}

export const NGWLayerContext = createContext<NGWLayerContextValue | null>(null);
NGWLayerContext.displayName = "NGWLayerContext";
