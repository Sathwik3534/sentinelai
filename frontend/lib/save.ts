/** Hands the report to the browser as a file. */
export function saveReport(markdown: string) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([markdown], { type: "text/markdown" }));
  link.download = "sentinelai-report.md";
  link.click();
  URL.revokeObjectURL(link.href);
}
