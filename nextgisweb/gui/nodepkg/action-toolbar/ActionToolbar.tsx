import { Fragment, useCallback, useRef } from "react";
import type { ComponentType, ReactElement, Ref } from "react";

import { useToken } from "@nextgisweb/gui/antd";

import { mergeStyles } from "../util";

import { ActionToolbarOverflow } from "./ActionToolbarOverflow";
import { useActionToolbar } from "./hook/useActionToolbar";
import type {
  ActionToolbarAction,
  ActionToolbarMode,
  ActionToolbarProps,
} from "./type";

import "./ActionToolbar.less";

export function ActionToolbar<
  P extends Record<string, any> = Record<string, any>,
>({
  ref,
  size,
  style,
  pad = false,
  borderBlockStart = false,
  borderBlockEnd = false,
  actions = [],
  rightActions = [],
  actionProps,
  children,
}: ActionToolbarProps<P> & { ref?: Ref<HTMLDivElement> }) {
  const toolbarRef = useRef<HTMLDivElement | null>(null);

  const { createButtonAction } = useActionToolbar({
    size,
    props: actionProps,
  });

  const getAction = useCallback(
    (
      action: ActionToolbarAction<P>,
      mode: ActionToolbarMode
    ): ReactElement | null => {
      if (action.type === "button") {
        return (
          <Fragment key={action.key}>
            {createButtonAction(action.button, mode)}
          </Fragment>
        );
      }

      if (typeof action.content === "function") {
        const ActionComponent = action.content as ComponentType<
          Record<string, unknown>
        >;
        return (
          <ActionComponent
            key={action.key}
            size={size}
            {...actionProps}
            mode={mode}
          />
        );
      }

      return <Fragment key={action.key}>{action.content}</Fragment>;
    },
    [actionProps, createButtonAction, size]
  );

  const { token } = useToken();
  const gap = style?.columnGap ?? style?.gap ?? token.marginXS;
  const border = `1px solid ${token.colorSplit}`;

  return (
    <div
      ref={(node) => {
        toolbarRef.current = node;
        if (typeof ref === "function") {
          ref(node);
        } else if (ref) {
          ref.current = node;
        }
      }}
      className="ngw-gui-action-toolbar action-toolbar"
      style={mergeStyles(
        { gap },
        pad && { padding: token.paddingSM },
        borderBlockStart && { borderBlockStart: border },
        borderBlockEnd && { borderBlockEnd: border },
        style
      )}
    >
      <ActionToolbarOverflow
        toolbarRef={toolbarRef}
        gap={gap}
        left={actions}
        right={rightActions}
        size={size}
        renderAction={getAction}
      />

      {children}
    </div>
  );
}
