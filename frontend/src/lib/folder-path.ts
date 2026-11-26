export function safeParts(path: string): string[] {
  const parts = path.split("/");
  if (parts.some((part) => !part || part === "." || part === ".." || part.includes("\\") || /[\x00-\x1f]/.test(part))) throw new Error("Invalid folder path");
  return parts;
}

export function outputPath(sourcePath: string, exportName: string): string[] {
  const parts = safeParts(sourcePath);
  parts.pop();
  if (safeParts(exportName).length !== 1) throw new Error("Invalid export filename");
  return [...parts, exportName];
}
