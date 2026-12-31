export function stripIndex(name: string): string {
  return name.replace(/(?:\/index)?\.(js|tsx?)$/, "");
}

// Reproduce Rsbuild's build-duration formatting.
export function formatDuration(milliseconds: number): string {
  const seconds = Math.round(milliseconds) / 1000;
  if (seconds < 10) {
    return `${seconds.toFixed(seconds < 0.01 ? 3 : 2)}s`;
  }

  const tenths = Math.round(seconds * 10);
  if (tenths < 600) return `${(tenths / 10).toFixed(1)}s`;

  const minutes = Math.floor(tenths / 600);
  const remainder = tenths % 600;
  if (remainder === 0) return `${minutes}m`;
  return `${minutes}m ${(remainder / 10).toFixed(remainder % 10 ? 1 : 0)}s`;
}
