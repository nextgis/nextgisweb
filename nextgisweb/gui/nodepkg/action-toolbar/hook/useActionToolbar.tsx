import { useCallback } from "react";

import { Tooltip } from "@nextgisweb/gui/antd";
import type { ButtonProps } from "@nextgisweb/gui/antd";
import { SvgIcon } from "@nextgisweb/gui/svg-icon";

import { ActionToolbarButton } from "../ActionToolbarButton";
import type {
  ActionToolbarMode,
  CreateButtonActionOptions,
  CreateButtonActionProps,
  UseActionToolbarProps,
} from "../type";

export function useActionToolbar<
  P extends CreateButtonActionProps = CreateButtonActionProps,
>({ size, props }: UseActionToolbarProps<P>) {
  const createButtonAction = useCallback(
    (
      {
        icon,
        title,
        disabled,
        action,
        tooltip,
        iconOnly,
        ...rest
      }: CreateButtonActionOptions<P>,
      mode: ActionToolbarMode
    ) => {
      const btnAction: ButtonProps = { size, ...rest };
      if (action) {
        const onClick = () => {
          action(props);
        };
        btnAction.onClick = onClick;
      }
      if (disabled) {
        btnAction.disabled =
          typeof disabled === "function" ? disabled(props) : disabled;
      }

      let iconElement;
      if (typeof icon === "string") {
        iconElement = <SvgIcon icon={icon} fill="currentColor" />;
      } else {
        iconElement = icon;
      }

      btnAction.icon = iconElement;

      if (mode !== "overflow" && (mode === "compact" || iconOnly) && icon) {
        return (
          <Tooltip title={title}>
            <ActionToolbarButton {...btnAction} />
          </Tooltip>
        );
      }

      const button = (
        <ActionToolbarButton {...btnAction}>{title}</ActionToolbarButton>
      );

      if (tooltip) {
        return <Tooltip title={tooltip}>{button}</Tooltip>;
      }
      return button;
    },
    [props, size]
  );

  return { createButtonAction };
}
