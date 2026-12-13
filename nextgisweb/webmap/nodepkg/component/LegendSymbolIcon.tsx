interface LegendSymbolIconProps {
  data?: string;
  opacity?: number | null;
}

export function LegendSymbolIcon({ data, opacity }: LegendSymbolIconProps) {
  if (!data) return null;

  return (
    <img
      src={`data:image/png;base64,${data}`}
      width={20}
      height={20}
      alt=""
      style={{ opacity: opacity ?? undefined }}
    />
  );
}
