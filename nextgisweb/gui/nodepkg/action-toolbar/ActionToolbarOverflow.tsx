import { useEffect, useMemo, useRef, useState } from "react";
import type { CSSProperties, ReactNode, RefObject } from "react";

import { gettext } from "@nextgisweb/pyramid/i18n";

import { Button, Flex, Popover } from "../antd";
import type { SizeType } from "../antd";

import { ActionToolbarModeContext } from "./ActionToolbarButton";
import { getToolbarLayout } from "./getToolbarLayout";
import type { ToolbarLayout } from "./getToolbarLayout";
import type {
  ActionToolbarAction,
  ActionToolbarMode,
  CreateButtonActionProps,
} from "./type";

import MoreIcon from "@nextgisweb/icon/material/more_vert";

interface ActionWidths {
  fullWidth?: number | null;
  compactWidth?: number | null;
}

const sameSet = (first: ReadonlySet<string>, second: ReadonlySet<string>) =>
  first.size === second.size && [...first].every((id) => second.has(id));

interface OverflowProps<P extends CreateButtonActionProps> {
  size?: SizeType;
  gap: NonNullable<CSSProperties["gap"]>;
  left: ActionToolbarAction<P>[];
  right: ActionToolbarAction<P>[];
  toolbarRef: RefObject<HTMLDivElement | null>;
  renderAction: (
    action: ActionToolbarAction<P>,
    mode: ActionToolbarMode
  ) => ReactNode;
}

export function ActionToolbarOverflow<P extends CreateButtonActionProps>({
  gap,
  size,
  left,
  right,
  toolbarRef,
  renderAction,
}: OverflowProps<P>) {
  const moreRef = useRef<HTMLAnchorElement | HTMLButtonElement>(null);
  const [layout, setLayout] = useState<ToolbarLayout>(() => ({
    compact: new Set(),
    hidden: new Set(),
  }));
  const [open, setOpen] = useState(false);
  const groups = useMemo(
    () =>
      [left, right].map((actions, side) =>
        actions.map((action) => ({
          id: side + ":" + String(action.key),
          action,
        }))
      ),
    [left, right]
  );
  const items = useMemo(() => groups.flat(), [groups]);
  const { compact, hidden } = layout;
  const overflow = hidden.size > 0;
  const slots = useRef(new Map<string, HTMLDivElement>());
  const actionWidths = useRef(new Map<string, ActionWidths>());

  useEffect(() => {
    const toolbar = toolbarRef.current;
    const more = moreRef.current;
    if (!toolbar || !more) return;

    const cache = new Map(
      items.map(({ id }) => [id, actionWidths.current.get(id) ?? {}])
    );
    actionWidths.current = cache;

    const widths = new Map<Element, number>();
    const observer = new ResizeObserver((entries) => {
      for (const { target, contentRect, borderBoxSize } of entries) {
        widths.set(
          target,
          target === more
            ? (borderBoxSize?.[0]?.inlineSize ?? more.offsetWidth)
            : contentRect.width
        );
      }
      const width = widths.get(toolbar);
      const moreWidth = widths.get(more);
      if (!width || moreWidth === undefined) return;

      const measured = [];
      for (const { id, action } of items) {
        const entry = cache.get(id)!;
        const slot = slots.current.get(id);
        if (slot) {
          const measuredWidth = slot.hasChildNodes() ? widths.get(slot) : null;
          if (measuredWidth === undefined) return;

          if (compact.has(id)) {
            entry.compactWidth =
              measuredWidth === null
                ? null
                : (action.minWidth ?? measuredWidth);
          } else {
            if (
              entry.fullWidth !== undefined &&
              entry.fullWidth !== measuredWidth
            ) {
              entry.compactWidth = undefined;
            }
            entry.fullWidth = measuredWidth;
          }
        }

        measured.push({ id, priority: action.priority ?? 0, ...entry });
      }

      const columnGap =
        typeof gap === "number"
          ? gap
          : parseFloat(getComputedStyle(toolbar).columnGap) || 0;
      const next = getToolbarLayout({
        gap: columnGap,
        width,
        items: measured,
        layout,
        moreWidth,
      });
      setLayout((current) =>
        sameSet(next.compact, current.compact) &&
        sameSet(next.hidden, current.hidden)
          ? current
          : next
      );
      if (!next.hidden.size) {
        setOpen(false);
      }
    });

    observer.observe(toolbar);
    observer.observe(more, { box: "border-box" });
    for (const slot of slots.current.values()) {
      observer.observe(slot);
    }
    return () => {
      observer.disconnect();
    };
  }, [compact, gap, items, layout, toolbarRef]);

  const renderItem = (
    { id, action }: (typeof items)[number],
    mode: ActionToolbarMode
  ) => {
    const inRow = mode !== "overflow";
    const minWidth = mode === "compact" ? action.minWidth : undefined;
    return (
      <div
        key={id}
        className="action-toolbar-slot"
        ref={
          inRow
            ? (node) => {
                if (node) {
                  slots.current.set(id, node);
                  return () => {
                    slots.current.delete(id);
                  };
                }
              }
            : undefined
        }
        style={minWidth === undefined ? undefined : { minWidth, flexShrink: 1 }}
      >
        <ActionToolbarModeContext value={mode}>
          {renderAction(action, mode)}
        </ActionToolbarModeContext>
      </div>
    );
  };

  const visible = ({ id }: (typeof items)[number]) => !hidden.has(id);
  const [leftItems, rightItems] = groups.map((group) => group.filter(visible));
  const spacerBeforeRight = !overflow || leftItems.length > 0;
  const renderInline = (item: (typeof items)[number]) =>
    renderItem(item, compact.has(item.id) ? "compact" : "full");
  const spacer = <div style={{ flex: 1 }} />;
  const msgMore = gettext("More actions");

  return (
    <>
      {leftItems.map(renderInline)}
      {spacerBeforeRight && spacer}
      {rightItems.map(renderInline)}
      {!spacerBeforeRight && spacer}
      <div
        className={overflow ? undefined : "action-toolbar-parked"}
        aria-hidden={!overflow || undefined}
      >
        <Popover
          fresh
          content={
            <Flex vertical className="action-toolbar-overflow-popup">
              {items
                .filter(({ id }) => hidden.has(id))
                .map((item) => renderItem(item, "overflow"))}
            </Flex>
          }
          open={overflow && open}
          onOpenChange={setOpen}
          placement="bottomRight"
          trigger="click"
        >
          <Button
            ref={moreRef}
            title={msgMore}
            icon={<MoreIcon />}
            size={size}
          />
        </Popover>
      </div>
    </>
  );
}
