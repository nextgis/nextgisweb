import type { CSSProperties, Key, ReactNode } from "react";

import type { ButtonProps, SizeType } from "../antd";

export type CreateButtonActionProps = Record<string, any>;
export interface UseActionToolbarProps<
  P extends CreateButtonActionProps = CreateButtonActionProps,
> {
  size?: SizeType;
  props?: P;
}

export interface CreateButtonActionOptions<
  P extends CreateButtonActionProps = CreateButtonActionProps,
> extends Omit<ButtonProps, "icon" | "disabled"> {
  icon?: ReactNode;
  action?: (val?: P) => void;
  disabled?: ((val?: P) => boolean) | boolean;
  tooltip?: string;
  iconOnly?: boolean;
}

export interface ActionToolbarItemBase {
  key: Key;
  /** Higher priorities stay visible longer. */
  priority?: number;
  minWidth?: number;
}

export interface ActionToolbarButtonItem<
  P extends CreateButtonActionProps = CreateButtonActionProps,
> extends ActionToolbarItemBase {
  type: "button";
  button: CreateButtonActionOptions<P>;
}

export type ActionToolbarMode = "full" | "compact" | "overflow";

export interface ActionToolbarRenderProps {
  size?: SizeType;
  mode: ActionToolbarMode;
}

export interface ActionToolbarComponentItem<
  P extends CreateButtonActionProps = CreateButtonActionProps,
> extends ActionToolbarItemBase {
  type: "component";
  content: ReactNode | ((props: P & ActionToolbarRenderProps) => ReactNode);
}

export type ActionToolbarAction<
  P extends CreateButtonActionProps = CreateButtonActionProps,
> = ActionToolbarButtonItem<P> | ActionToolbarComponentItem<P>;

export interface ActionToolbarProps<
  P extends CreateButtonActionProps = CreateButtonActionProps,
> {
  size?: SizeType;
  style?: CSSProperties;
  pad?: boolean;
  borderBlockStart?: boolean;
  borderBlockEnd?: boolean;
  actions?: ActionToolbarAction<P>[];
  rightActions?: ActionToolbarAction<P>[];
  actionProps?: P;
  children?: ReactNode;
}
