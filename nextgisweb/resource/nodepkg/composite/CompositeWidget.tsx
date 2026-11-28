import { observer } from "mobx-react-lite";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { ActionToolbar } from "@nextgisweb/gui/action-toolbar";
import type {
  ActionToolbarAction,
  ActionToolbarProps,
} from "@nextgisweb/gui/action-toolbar";
import {
  Button,
  Dropdown,
  Space,
  Spin,
  Tabs,
  theme,
} from "@nextgisweb/gui/antd";
import type { TabsProps } from "@nextgisweb/gui/antd";
import { SaveButton, TabsLabelBadge } from "@nextgisweb/gui/component";
import { ErrorModal, errorModal } from "@nextgisweb/gui/error";
import { useUnsavedChanges } from "@nextgisweb/gui/hook";
import { EditIcon } from "@nextgisweb/gui/icon";
import { route } from "@nextgisweb/pyramid/api";
import { gettext } from "@nextgisweb/pyramid/i18n";

import type { ActiveOnOptions, EditorStore } from "../type";

import { CompositeStore } from "./CompositeStore";
import type { CompositeSetup } from "./CompositeStore";

import { EllipsisOutlined } from "@ant-design/icons";

import "./CompositeWidget.less";

const msgCreate = gettext("Create");
const msgCreateEdit = gettext("Create and edit");
const msgSave = gettext("Save");
const msgSaving = gettext("Please wait. Processing request...");

type TabItem = NonNullable<TabsProps["items"]>[number] & {
  order?: number;
};

interface TabsLabelProps {
  composite: CompositeStore;
  member: EditorStore;
  title: string;
}

const TabsLabel = observer<TabsLabelProps>(({ composite, member, title }) => {
  return (
    <TabsLabelBadge
      error={composite.validate && !member.isValid}
      dirty={member.dirty}
      counter={member.counter}
    >
      {title}
    </TabsLabelBadge>
  );
});

TabsLabel.displayName = "TabsLabel";

export interface CompositeWidgetProps {
  setup: CompositeSetup;
  store?: CompositeStore;
  actions?: ActionToolbarAction[];
  rightActions?: ActionToolbarAction[];
  unsavedChanges?: boolean;
  onDirty?: (dirty: boolean) => void;
  onSave?: () => void | Promise<void>;
}

const CompositeWidget = observer(
  ({
    setup,
    store,
    actions: actionsProp,
    rightActions,
    unsavedChanges,
    onDirty,
    onSave,
  }: CompositeWidgetProps) => {
    const [activeKey, setActiveKey] = useState<string>();
    const [composite] = useState(() => store || new CompositeStore({ setup }));
    const [redirecting, setRedirecting] = useState(false);
    const initRef = useRef(false);

    const { operation } = composite;
    const { availableMembers, dirty } = composite;
    const { disable: disableUnsavedChanges } = useUnsavedChanges({
      dirty,
      initiallyEnabled: unsavedChanges,
    });

    useEffect(() => {
      onDirty?.(dirty);
    }, [dirty, onDirty]);

    const items = useMemo<TabItem[]>(() => {
      if (!availableMembers) return [];
      return availableMembers
        .map(({ store, key, widget: Widget }) => {
          const tab: TabItem = {
            key,
            order: Widget.order,
            label: (
              <TabsLabel
                composite={composite}
                member={store}
                title={Widget.title!}
              />
            ),
            children: <Widget store={store} />,
          };
          return tab;
        })
        .sort((a, b) => (a.order ?? 0) - (b.order ?? 0));
    }, [composite, availableMembers]);

    useEffect(() => {
      const selected = availableMembers?.find((member) => {
        const activateOn: ActiveOnOptions = member.widget.activateOn || {};
        if (activateOn[operation]) {
          return true;
        }
      });
      if (selected) {
        setActiveKey(selected.key);
      }
    }, [availableMembers, operation]);

    useEffect(() => {
      if (initRef.current) {
        return;
      }

      initRef.current = true;
      composite.init().catch();
    }, [composite]);

    const submit = useCallback(
      async (edit: boolean = false) => {
        setRedirecting(true);

        let id;
        try {
          ({ id } = await composite.submit());
        } catch (err) {
          setRedirecting(false);
          errorModal(err);
          return;
        }

        disableUnsavedChanges();
        const routeName = edit ? "resource.update" : "resource.show";
        if (onSave) {
          onSave();
        } else {
          window.location.href = route(routeName, { id }).url();
        }
      },
      [composite, disableUnsavedChanges, onSave]
    );

    const inProgress = composite.loading || composite.saving || redirecting;

    const toolbarProps: Partial<ActionToolbarProps> = useMemo(() => {
      const actions: ActionToolbarAction[] = [];

      if (operation === "create") {
        actions.push({
          type: "component",
          key: "create",
          content: (
            <Space.Compact>
              <Button
                type="primary"
                disabled={inProgress}
                onClick={() => submit(false)}
              >
                {msgCreate}
              </Button>

              <Dropdown
                menu={{
                  items: [
                    {
                      key: "create_edit",
                      label: msgCreateEdit,
                      icon: <EditIcon />,
                      onClick: () => submit(true),
                    },
                  ],
                }}
                disabled={inProgress}
              >
                <Button type="primary" icon={<EllipsisOutlined />} />
              </Dropdown>
            </Space.Compact>
          ),
        });
      } else if (operation === "update") {
        actions.push({
          type: "component",
          key: "save",
          content: (
            <SaveButton disabled={inProgress} onClick={() => submit(false)}>
              {msgSave}
            </SaveButton>
          ),
        });
      }
      if (actionsProp) {
        actions.push(...actionsProp);
      }
      return { actions, rightActions };
    }, [actionsProp, inProgress, operation, rightActions, submit]);

    const { token } = theme.useToken();

    if (composite.error) {
      return <ErrorModal error={composite.error}></ErrorModal>;
    }

    return (
      <div className="ngw-resource-composite">
        <Spin
          size="large"
          styles={{
            root: {
              display: inProgress ? undefined : "none",
              flexGrow: 1,
              justifyContent: "center",
              border: `1px solid ${token.colorBorderSecondary}`,
              borderRadius: token.borderRadius,
            },
            // Fix gap between indicator and description, it doesn't
            // respect component size for some reason.
            section: { gap: token.paddingLG },
          }}
          description={composite.saving || redirecting ? msgSaving : ""}
        />
        <Tabs
          style={{ display: inProgress ? "none" : undefined }}
          size="large"
          type="card"
          activeKey={activeKey}
          onChange={setActiveKey}
          items={items}
          parentHeight
        />

        <ActionToolbar {...toolbarProps} />
      </div>
    );
  }
);

CompositeWidget.displayName = "CompositeWidget";

export default CompositeWidget;
