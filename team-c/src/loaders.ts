import { readFile } from "node:fs/promises";
import { basename } from "node:path";
import { RawDocument, RawDocumentSchema } from "./schemas.js";

/**
 * Loads a plain-text or markdown file into a normalized RawDocument.
 */
export async function loadTextFile(
  filePath: string,
  sourceId?: string
): Promise<RawDocument> {
  const rawText = await readFile(filePath, "utf-8");
  return RawDocumentSchema.parse({
    sourceId: sourceId ?? `doc:${basename(filePath)}`,
    sourceType: "document",
    origin: filePath,
    rawText,
    timestamp: new Date().toISOString(),
  });
}

/**
 * Parses a raw RFC-822 / .eml string into a normalized RawDocument.
 */
export function loadEmailText(
  rawEmail: string,
  sourceId: string
): RawDocument {
  const headerEnd = rawEmail.search(/\r?\n\r?\n/);
  const headers = headerEnd !== -1 ? rawEmail.slice(0, headerEnd) : "";
  const body = headerEnd !== -1 ? rawEmail.slice(headerEnd).trim() : rawEmail;

  const fromMatch = headers.match(/^From:\s*(.+)$/im);
  const origin = fromMatch ? fromMatch[1].trim() : "unknown-sender";

  return RawDocumentSchema.parse({
    sourceId,
    sourceType: "email",
    origin,
    rawText: body,
    timestamp: new Date().toISOString(),
  });
}
