import type { IObservableArray } from "mobx";
import type { ReactNode, RefObject } from "react";

import type { ActionToolbarRenderProps } from "../action-toolbar";

import type { ComplexTreeEnvironment } from "./ComplexTree";

export type FocusTableItem = NonNullable<unknown>;

export interface FocusTableStore<I extends FocusTableItem> {
  getItemChildren: (item: I | null) => IObservableArray<I> | undefined;
  getItemContainer: (item: I) => IObservableArray<I>;
  getItemParent: (item: I) => I | null;
  getItemError?: (item: I) => string | boolean | undefined;
}

export interface FocusTableAction<
  C,
  E = ComplexTreeEnvironment<NonNullable<C>>,
> {
  key: string;
  title: string;
  icon?: ReactNode;
  placement?: "left" | "right";
  danger?: boolean;
  tooltip?: string;
  callback: (ctx: C, env: E) => void;
  component?: (props: FocusTableActionComponentProps<C, E>) => ReactNode;
}

export interface FocusTableActionComponentProps<
  C,
  E = ComplexTreeEnvironment<NonNullable<C>>,
> extends ActionToolbarRenderProps {
  context: C;
  environmentRef: RefObject<E>;
}

export type FocusTableActions<
  C,
  E = NonNullable<C> extends FocusTableItem
    ? ComplexTreeEnvironment<NonNullable<C>>
    : never,
  M = undefined,
> =
  | (
      | FocusTableAction<C, E>
      | ((context: C, modifier: M) => FocusTableAction<C, E>[])
    )[]
  | ((context: C) => FocusTableAction<C, E>[]);
