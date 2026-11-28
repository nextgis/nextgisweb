export interface ToolbarLayout {
  compact: ReadonlySet<string>;
  hidden: ReadonlySet<string>;
}

interface ActionWidth {
  id: string;
  priority: number;
  fullWidth?: number | null;
  compactWidth?: number | null;
}

export function getToolbarLayout({
  gap,
  items,
  width,
  layout,
  moreWidth,
}: {
  gap: number;
  items: ActionWidth[];
  width: number;
  layout: ToolbarLayout;
  moreWidth: number;
}): ToolbarLayout {
  const slotWidth = (value: number | null | undefined) =>
    value === null ? 0 : (value ?? 0) + gap;
  const fullWidth = (item: ActionWidth) =>
    slotWidth(
      item.fullWidth === undefined ? item.compactWidth : item.fullWidth
    );

  const compact = new Set<string>();
  const hidden = new Set<string>();
  let required = items.reduce((total, item) => total + fullWidth(item), 0);
  if (required <= width) return { compact, hidden };

  const hideOrder = [...items]
    .reverse()
    .sort((a, b) => a.priority - b.priority);
  for (const item of hideOrder) {
    const fullSize = fullWidth(item);
    if (fullSize === 0) continue;

    if (item.compactWidth === undefined) {
      return {
        compact: new Set([...layout.compact, item.id]),
        hidden: layout.hidden,
      };
    }

    const savings = fullSize - slotWidth(item.compactWidth);
    if (savings <= 0) continue;
    compact.add(item.id);
    required -= savings;
    if (required <= width) return { compact, hidden };
  }

  required += moreWidth + gap;
  for (const item of hideOrder) {
    const itemWidth = compact.has(item.id)
      ? slotWidth(item.compactWidth)
      : fullWidth(item);
    if (itemWidth === 0) continue;
    required -= itemWidth;
    hidden.add(item.id);
    if (required <= width) break;
  }

  return { compact, hidden };
}
