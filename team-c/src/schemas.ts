import { z } from "zod";

export const RawDocumentSchema = z.object({
  sourceId: z.string().min(1),
  sourceType: z.enum(["email", "document", "web"]),
  origin: z.string().min(1),
  rawText: z.string(),
  timestamp: z.string().datetime().optional(),
});
export type RawDocument = z.infer<typeof RawDocumentSchema>;

export const ExtractedFactSchema = z.object({
  claim: z.string().min(1),
  extractorVersion: z.string().min(1),
  spanStart: z.number().int().nonnegative(),
  spanEnd: z.number().int().nonnegative(),
  quote: z.string().min(1),
});
export type ExtractedFact = z.infer<typeof ExtractedFactSchema>;

export const IngestionReportSchema = z.object({
  sourceId: z.string().min(1),
  status: z.enum(["accepted", "blocked", "error"]),
  reason: z.string().optional(),
  factsExtracted: z.number().int().nonnegative().default(0),
  factsAdded: z.number().int().nonnegative().default(0),
  latencyMs: z.number().nonnegative().optional(),
});
export type IngestionReport = z.infer<typeof IngestionReportSchema>;

export const ActionUsageLogSchema = z.object({
  actionId: z.string().min(1),
  factIdsUsed: z.array(z.string()),
  timestamp: z.string().datetime(),
});
export type ActionUsageLog = z.infer<typeof ActionUsageLogSchema>;
