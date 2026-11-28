import { createContext, use } from "react";
import type { ComponentProps } from "react";

import { Button, useToken } from "@nextgisweb/gui/antd";

import type { ActionToolbarMode } from "./type";

export const ActionToolbarModeContext =
  createContext<ActionToolbarMode>("full");
ActionToolbarModeContext.displayName = "ActionToolbarModeContext";

export function ActionToolbarButton({
  type,
  block,
  style,
  ...props
}: ComponentProps<typeof Button>) {
  const inOverflow = use(ActionToolbarModeContext) === "overflow";
  const { token } = useToken();

  return (
    <Button
      {...props}
      type={inOverflow ? "text" : type}
      block={inOverflow || block}
      style={
        inOverflow
          ? {
              ...style,
              height: "auto",
              textAlign: "start",
              minHeight: token.controlHeightLG,
              whiteSpace: "normal",
              paddingBlock: token.paddingXXS,
              justifyContent: "flex-start",
            }
          : style
      }
    />
  );
}
