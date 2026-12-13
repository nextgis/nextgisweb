import { downloadBlob } from "./downloadBlob";

export function downloadCsv(
  csvContent: string,
  filename: string = "export.csv"
): void {
  const blob = new Blob([csvContent], { type: "text/csv;charset=utf-8;" });

  downloadBlob(blob, filename);
}
