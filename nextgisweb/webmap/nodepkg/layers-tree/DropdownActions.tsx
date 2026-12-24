import { observer } from "mobx-react-lite";
import { Fragment, useCallback, useEffect, useRef, useState } from "react";
import type { ReactElement } from "react";

import { Divider, Dropdown } from "@nextgisweb/gui/antd";
import type { MenuProps } from "@nextgisweb/gui/antd";
import { CentralLoading } from "@nextgisweb/gui/component";
import { SvgIcon } from "@nextgisweb/gui/svg-icon";
import { useAbortController } from "@nextgisweb/pyramid/hook";

import { useDisplayContext } from "../display/context";
import type { TreeItemStore } from "../store/tree-store/TreeItemStore";

import MoreVertIcon from "@nextgisweb/icon/material/more_vert/outline";

import "./DropdownActions.less";

interface DropdownActionsProps {
  nodeData: TreeItemStore;
  moreClickId?: number;
  setMoreClickId: (id: number | undefined) => void;
  update: boolean;
  setUpdate: (update: boolean) => void;
}

interface DropdownPluginsProps {
  menuItems: MenuProps["items"];
  customMenuItems: ReactElement[];
  onOpenChange?: () => void;
}

const DropdownPlugins = observer(
  ({ customMenuItems, menuItems, onOpenChange }: DropdownPluginsProps) => {
    return (
      <Dropdown
        menu={{
          items: menuItems,
          onClick: ({ domEvent }) => {
            domEvent.stopPropagation();
          },
        }}
        onOpenChange={onOpenChange}
        trigger={["click"]}
        destroyOnHidden
        open
        placement="bottomRight"
        align={{
          offset: [0, 0],
          overflow: { adjustX: true, adjustY: true, shiftY: true },
        }}
        popupRender={(menu) => (
          <div
            className="dropdown-content"
            onClick={(e) => {
              e.stopPropagation();
            }}
          >
            <>
              {menu}
              {!!customMenuItems.length && (
                <>
                  <Divider style={{ margin: 0 }} />
                  <div className="ant-dropdown-menu">{customMenuItems}</div>
                </>
              )}
            </>
          </div>
        )}
      >
        <span
          className="more"
          onClick={(e) => {
            e.preventDefault();
            e.stopPropagation();
          }}
        >
          <MoreVertIcon />
        </span>
      </Dropdown>
    );
  }
);

DropdownPlugins.displayName = "DropdownPlugins";

export function DropdownActions(props: DropdownActionsProps) {
  const { nodeData, moreClickId, setMoreClickId, update, setUpdate } = props;
  const { id } = nodeData;
  const { display } = useDisplayContext();
  const { makeSignal } = useAbortController();

  const [menuItems, setMenuItems] = useState<MenuProps["items"]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [customMenuItems, setCustomMenuItems] = useState<ReactElement[]>([]);

  const canceledRef = useRef(false);

  const isLoadingRef = useRef(false);

  useEffect(() => {
    canceledRef.current = false;
    return () => {
      canceledRef.current = true;
    };
  }, []);

  const startup = useCallback(async () => {
    if (isLoadingRef.current) return;
    isLoadingRef.current = true;

    try {
      setIsLoading(true);
      await display.installPlugins(Object.keys(nodeData.plugin));
      if (canceledRef.current) return;
      const plugins = display.availablePlugins;

      const failedPlugins = new Set<string>();
      await Promise.all(
        Object.keys(nodeData.plugin).map(async (keyPlugin) => {
          const plugin = plugins[keyPlugin];
          if (
            !plugin?.prepareMenu ||
            plugin.type !== nodeData.type ||
            !nodeData.plugin[keyPlugin]
          ) {
            return;
          }

          try {
            await plugin.prepareMenu(nodeData);
          } catch {
            failedPlugins.add(keyPlugin);
          }
        })
      );
      if (canceledRef.current) return;

      const newMenuItems: (NonNullable<MenuProps["items"]>[number] & {
        order?: number;
      })[] = [];
      const newCustomMenuItems: ReactElement[] = [];

      for (const keyPlugin in plugins) {
        const plugin = plugins[keyPlugin];
        if (
          !plugin ||
          failedPlugins.has(keyPlugin) ||
          plugin.type !== nodeData.type ||
          !plugin.getPluginState
        ) {
          continue;
        }
        const { render } = plugin;
        const pluginInfo = plugin.getPluginState(nodeData);
        const pluginRunOptions = {
          signal: makeSignal(),
        };

        if (pluginInfo.enabled) {
          if (plugin.getMenuItem) {
            const { icon, title, onClick, order } = plugin.getMenuItem(
              nodeData,
              pluginRunOptions
            );
            const onClick_ = async () => {
              if (plugin) {
                if (onClick) {
                  onClick();
                } else if (plugin.run) {
                  const result = await plugin.run(nodeData, pluginRunOptions);
                  if (result !== undefined) {
                    setUpdate(!update);
                  }
                }
              }
              setMoreClickId(undefined);
            };

            newMenuItems.push({
              key: keyPlugin,
              order,
              onClick: onClick_,
              icon:
                typeof icon === "string" ? (
                  <SvgIcon className="icon" icon={icon} fill="currentColor" />
                ) : (
                  icon
                ),
              label: title,
            });
          } else if (render) {
            newCustomMenuItems.push(
              <Fragment key={keyPlugin}>
                {render.call(plugin, pluginInfo)}
              </Fragment>
            );
          }
        }
      }

      const sortedMenuItems = [...newMenuItems].sort((a, b) => {
        const orderA = a.order ?? 0;
        const orderB = b.order ?? 0;

        if (orderA !== orderB) {
          return orderA - orderB;
        }

        return String(a.key).localeCompare(String(b.key));
      });

      setMenuItems(sortedMenuItems);
      setCustomMenuItems(newCustomMenuItems);
      setMoreClickId(id);
    } finally {
      isLoadingRef.current = false;
      setIsLoading(false);
    }
  }, [display, id, makeSignal, nodeData, setMoreClickId, setUpdate, update]);

  if (moreClickId === undefined || moreClickId !== id) {
    return (
      <span
        className="more action-btn"
        onClick={(e) => {
          e.preventDefault();
          e.stopPropagation();
          startup();
        }}
      >
        {isLoading ? <CentralLoading /> : <MoreVertIcon />}
      </span>
    );
  }

  return (
    <DropdownPlugins
      onOpenChange={() => {
        setMoreClickId(undefined);
      }}
      menuItems={menuItems}
      customMenuItems={customMenuItems}
    />
  );
}
