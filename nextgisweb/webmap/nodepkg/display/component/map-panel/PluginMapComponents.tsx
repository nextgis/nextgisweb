import { observer } from "mobx-react-lite";
import { Suspense } from "react";

import type { Display } from "../../Display";

export const PluginMapComponents = observer(
  ({ display }: { display: Display }) => {
    const plugins = display.availablePlugins;
    const pluginKeys = Object.keys(plugins).sort();

    return (
      <>
        {pluginKeys.map((key) => {
          const plugin = plugins[key];
          const RenderMap = plugin.renderMap;
          if (!RenderMap) {
            return null;
          }

          return (
            <Suspense key={plugin.identity}>
              <RenderMap display={display} identity={plugin.identity} />
            </Suspense>
          );
        })}
      </>
    );
  }
);

PluginMapComponents.displayName = "PluginMapComponents";
