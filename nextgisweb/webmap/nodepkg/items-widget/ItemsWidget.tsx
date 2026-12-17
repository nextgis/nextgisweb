import { sortBy } from "lodash-es";
import { observer } from "mobx-react-lite";
import { useMemo, useState } from "react";
import type { ComponentProps, ReactNode } from "react";

import { ActionToolbarButton } from "@nextgisweb/gui/action-toolbar";
import {
  Button,
  CheckboxValue,
  Dropdown,
  Flex,
  InputValue,
  Select,
  Space,
} from "@nextgisweb/gui/antd";
import { LotMV } from "@nextgisweb/gui/arm";
import { InputOpacity, InputScaleDenom } from "@nextgisweb/gui/component";
import { FocusTable, action } from "@nextgisweb/gui/focus-table";
import type {
  FocusTableAction,
  FocusTableActionComponentProps,
} from "@nextgisweb/gui/focus-table";
import { Area, Lot } from "@nextgisweb/gui/mayout";
import { useAbortController } from "@nextgisweb/pyramid/hook";
import { gettext } from "@nextgisweb/pyramid/i18n";
import { ResourceSelect } from "@nextgisweb/resource/component";
import { useFocusTablePicker } from "@nextgisweb/resource/component/resource-picker/hook/useFocusTablePicker";
import type { EditorWidget } from "@nextgisweb/resource/type";
import { getEffectiveDisplayName } from "@nextgisweb/resource/util/getEffectiveDisplayName";
import settings from "@nextgisweb/webmap/client-settings";

import { LegendSymbolsSelect, msgLegendSymbolsLabel } from "../component";
import { useOptionalDisplayContext } from "../display/context";

import { DrawOrderTable } from "./DrawOrder";
import { Group, Layer } from "./Item";
import type { ItemObject } from "./Item";
import type { ItemsStore } from "./ItemsStore";

import MoreVertIcon from "@nextgisweb/icon/material/more_vert/outline";
import CurrentScaleIcon from "@nextgisweb/icon/material/my_location";
import ReorderIcon from "@nextgisweb/icon/material/reorder";
import CollapseAllIcon from "@nextgisweb/icon/material/unfold_less/outline";
import ExpandAllIcon from "@nextgisweb/icon/material/unfold_more/outline";

const { adapters } = settings;

const msgDisplayName = gettext("Display name");
const msgExpanded = gettext("Expanded");
const msgExclusive = gettext("Exclusive");
const msgEnabled = gettext("Enabled");
const msgIdentifiable = gettext("Identifiable");
const msgResource = gettext("Resource");
const msgOpacity = gettext("Opacity");
const msgMinScaleDenom = gettext("Min scale");
const msgMaxScaleDenom = gettext("Max scale");
const msgAdapter = gettext("Adapter");
const msgLayer = gettext("Layer");
const msgGroup = gettext("Group");
const msgCollapseAll = gettext("Collapse all");
const msgExpandAll = gettext("Expand all");
const msgGroupExpansion = gettext("Group expansion");
const msgDrawOrderEdit = gettext("Edit draw order");
const msgDrawOrderCustomize = gettext("Customize draw order");
const msgUseCurrentScale = gettext("Use current map scale");

export interface LayerWidgetProps {
  item: Layer;
}

export const GroupWidget = observer(({ item }: { item: Group }) => {
  return (
    <Area pad>
      <LotMV
        label={msgDisplayName}
        value={item.displayName}
        component={InputValue}
      />
      <Lot>
        <Space size="middle" wrap>
          <CheckboxValue {...item.groupEnabled.cprops()}>
            {msgEnabled}
          </CheckboxValue>
          <CheckboxValue {...item.groupExpanded.cprops()}>
            {msgExpanded}
          </CheckboxValue>
          <CheckboxValue {...item.groupExclusive.cprops()}>
            {msgExclusive}
          </CheckboxValue>
        </Space>
      </Lot>
    </Area>
  );
});

GroupWidget.displayName = "GroupWidget";

const adapterOptions = sortBy(
  Object.entries(adapters).map(([k, v]) => ({
    value: k,
    label: v.display_name,
  })),
  "value"
);

type ScaleDenomInputProps = ComponentProps<typeof InputScaleDenom> & {
  addon?: ReactNode;
};

function ScaleDenomInput({ addon, style, ...props }: ScaleDenomInputProps) {
  const input = (
    <InputScaleDenom {...props} style={{ width: "100%", ...style }} />
  );

  if (addon === undefined || addon === null) {
    return input;
  }

  return (
    <Space.Compact style={{ display: "flex", width: "100%" }}>
      {input}
      <Space.Addon>{addon}</Space.Addon>
    </Space.Compact>
  );
}

function CurrentScaleButton({ onClick }: { onClick: () => void }) {
  return (
    <Button
      icon={<CurrentScaleIcon />}
      size="small"
      title={msgUseCurrentScale}
      type="text"
      onClick={onClick}
    />
  );
}

export const LayerWidget = observer(({ item }: LayerWidgetProps) => {
  const displayContext = useOptionalDisplayContext();

  const applyCurrentScale = (setValue: (value: number) => void) => {
    const scale = displayContext?.display.map.scale;
    if (scale === undefined) return;

    setValue(Math.round(scale));
  };

  const minScaleDenomAddon = displayContext ? (
    <CurrentScaleButton
      onClick={() =>
        applyCurrentScale((value) => {
          item.layerMinScaleDenom.value = value;
        })
      }
    />
  ) : undefined;
  const maxScaleDenomAddon = displayContext ? (
    <CurrentScaleButton
      onClick={() =>
        applyCurrentScale((value) => {
          item.layerMaxScaleDenom.value = value;
        })
      }
    />
  ) : undefined;

  return (
    <Area pad cols={2}>
      <LotMV
        row
        label={msgDisplayName}
        value={item.displayName}
        component={InputValue}
      />
      <Lot row>
        <Space size="middle">
          <CheckboxValue {...item.layerEnabled.cprops()}>
            {msgEnabled}
          </CheckboxValue>
          <CheckboxValue {...item.layerIdentifiable.cprops()}>
            {msgIdentifiable}
          </CheckboxValue>
        </Space>
      </Lot>
      <LotMV
        row
        label={msgResource}
        value={item.layerStyleId}
        component={ResourceSelect}
        props={{
          readOnly: true,
          style: { width: "100%" },
          pickerOptions: {
            initParentId: item.store.composite.parent,
          },
        }}
      />
      <LotMV
        label={msgMinScaleDenom}
        value={item.layerMinScaleDenom}
        component={ScaleDenomInput}
        props={{
          addon: minScaleDenomAddon,
          style: { width: "100%" },
        }}
      />
      <LotMV
        label={msgMaxScaleDenom}
        value={item.layerMaxScaleDenom}
        component={ScaleDenomInput}
        props={{
          addon: maxScaleDenomAddon,
          style: { width: "100%" },
        }}
      />
      <LotMV
        row
        label={msgLegendSymbolsLabel}
        value={item.layerLegendSymbols}
        component={LegendSymbolsSelect}
        props={{ allowClear: true, style: { width: "100%" } }}
      />
      <LotMV
        row
        label={msgAdapter}
        value={item.layerAdapter}
        component={Select<string>}
        props={{
          style: { width: "100%" },
          options: adapterOptions,
        }}
      />
      <LotMV
        row
        label={msgOpacity}
        value={item.layerOpacity}
        component={InputOpacity}
      />
    </Area>
  );
});

LayerWidget.displayName = "LayerWidget";

function GroupExpansionAction({
  environmentRef,
  mode,
  size,
}: FocusTableActionComponentProps<ItemObject | null>) {
  const [availability, setAvailability] = useState({
    canCollapse: true,
    canExpand: true,
  });

  const setExpanded = (expanded: boolean) => {
    environmentRef.current?.setAllExpanded(expanded);
  };

  if (mode === "overflow") {
    return (
      <Flex vertical style={{ width: "100%" }}>
        <ActionToolbarButton
          size={size}
          icon={<CollapseAllIcon />}
          onClick={() => setExpanded(false)}
        >
          {msgCollapseAll}
        </ActionToolbarButton>
        <ActionToolbarButton
          size={size}
          icon={<ExpandAllIcon />}
          onClick={() => setExpanded(true)}
        >
          {msgExpandAll}
        </ActionToolbarButton>
      </Flex>
    );
  }

  return (
    <Dropdown
      trigger={["click"]}
      placement="bottomRight"
      onOpenChange={(open) => {
        const env = environmentRef.current;
        if (!open || !env) return;

        let canCollapse = false;
        let canExpand = false;
        const visitGroups = (items: ItemObject[]) => {
          for (const item of items) {
            if (!(item instanceof Group)) continue;

            if (env.isExpanded(item)) {
              canCollapse = true;
            } else {
              canExpand = true;
            }
            visitGroups(item.children);
          }
        };

        visitGroups(env.store.getItemChildren(null) ?? []);
        setAvailability({ canCollapse, canExpand });
      }}
      menu={{
        items: [
          availability.canCollapse
            ? {
                key: "collapseAll",
                label: msgCollapseAll,
                icon: <CollapseAllIcon />,
              }
            : null,
          availability.canExpand
            ? {
                key: "expandAll",
                label: msgExpandAll,
                icon: <ExpandAllIcon />,
              }
            : null,
        ],
        onClick: ({ key }) => setExpanded(key === "expandAll"),
      }}
    >
      <ActionToolbarButton
        type="text"
        size={size}
        title={msgGroupExpansion}
        icon={<MoreVertIcon />}
      />
    </Dropdown>
  );
}

export const ItemsWidget: EditorWidget<ItemsStore> = observer(({ store }) => {
  const { makeSignal } = useAbortController();
  const [drawOrderEdit, setDrawOrderEdit] = useState(false);
  const { pickToFocusTable } = useFocusTablePicker({
    initParentId: store.composite.parent || undefined,
  });

  const drawOrderEnabled = store.drawOrderEnabled.value;
  const hasGroups = store.items.some((item) => item instanceof Group);
  const { tableActions, itemActions } = useMemo(
    () => ({
      tableActions: [
        pickToFocusTable<ItemObject>(
          async (res) => {
            const displayName = await getEffectiveDisplayName(res, {
              signal: makeSignal(),
            });
            return new Layer(store, {
              display_name: displayName,
              layer_style_id: res.id,
            });
          },
          {
            title: msgLayer,
            pickerOptions: {
              requireInterface: "IRenderableStyle",
              multiple: true,
            },
          }
        ),
        action.addItem<ItemObject, Group>(
          () =>
            new Group(store, {
              display_name: gettext(msgGroup),
            }),
          {
            key: "add_group",
            title: msgGroup,
          }
        ),
        (context: ItemObject | null): FocusTableAction<ItemObject | null>[] => {
          if (context) return [];
          return [
            {
              key: "draw_order",
              title: drawOrderEnabled
                ? msgDrawOrderEdit
                : msgDrawOrderCustomize,
              icon: <ReorderIcon />,
              placement: "left",
              callback: () => setDrawOrderEdit(true),
            },
          ];
        },
        () => {
          if (!hasGroups) return [];

          const groupAction: FocusTableAction<ItemObject | null> = {
            key: "group_expansion",
            title: msgExpandAll,
            placement: "right",
            component: GroupExpansionAction,
            callback: (_, env) => env.setAllExpanded(true),
          };
          return [groupAction];
        },
      ],
      itemActions: [action.deleteItem<ItemObject>()],
    }),
    [drawOrderEnabled, hasGroups, makeSignal, pickToFocusTable, store]
  );

  return drawOrderEdit ? (
    <DrawOrderTable store={store} close={() => setDrawOrderEdit(false)} />
  ) : (
    <FocusTable<ItemObject>
      store={store}
      title={(item) => item.displayName.value}
      tableActions={tableActions}
      itemActions={itemActions}
      renderDetail={({ item }) =>
        item instanceof Group ? (
          <GroupWidget item={item} />
        ) : (
          <LayerWidget item={item} />
        )
      }
    />
  );
});

ItemsWidget.displayName = "ItemsWidget";
ItemsWidget.title = gettext("Layers");
ItemsWidget.activateOn = { create: true, update: true };
ItemsWidget.order = -50;
