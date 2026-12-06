import { MemoryApiClient } from "./client.js";
import {
  ClaimExtractorFn,
  DEFAULT_EXTRACTOR_VERSION,
  defaultSentenceExtractor,
  extractFacts,
} from "./extractor.js";
import {
  ActionUsageLog,
  ActionUsageLogSchema,
  IngestionReport,
  IngestionReportSchema,
  RawDocument,
} from "./schemas.js";
import { checkTrust, TrustPolicy } from "./trustGate.js";

export interface AgentHarnessOptions {
  client: MemoryApiClient;
  trustPolicy?: TrustPolicy;
  extractorFn?: ClaimExtractorFn;
  extractorVersion?: string;
  onReport?: (report: IngestionReport) => void;
  onActionUsage?: (log: ActionUsageLog) => void;
}

/**
 * Connects Team C's ingestion pipeline and action-usage tracking to an AI agent's runtime.
 */
export class AgentMemoryHarness {
  private readonly client: MemoryApiClient;
  private readonly trustPolicy: TrustPolicy;
  private readonly extractorFn: ClaimExtractorFn;
  private readonly extractorVersion: string;
  private readonly onReport?: (report: IngestionReport) => void;
  private readonly onActionUsage?: (log: ActionUsageLog) => void;
  private readonly usageLogs: ActionUsageLog[] = [];

  constructor(options: AgentHarnessOptions) {
    this.client = options.client;
    this.trustPolicy = options.trustPolicy ?? {};
    this.extractorFn = options.extractorFn ?? defaultSentenceExtractor;
    this.extractorVersion = options.extractorVersion ?? DEFAULT_EXTRACTOR_VERSION;
    this.onReport = options.onReport;
    this.onActionUsage = options.onActionUsage;
  }

  /**
   * Runs trust gating, fact extraction, memory push, and emits a Team D report.
   */
  async ingest(doc: RawDocument): Promise<IngestionReport> {
    const startMs = Date.now();
    const trust = checkTrust(doc, this.trustPolicy);

    if (!trust.allowed) {
      const blockedReport = IngestionReportSchema.parse({
        sourceId: doc.sourceId,
        status: "blocked",
        reason: trust.reason,
        factsExtracted: 0,
        factsAdded: 0,
        latencyMs: Date.now() - startMs,
      });
      this.onReport?.(blockedReport);
      return blockedReport;
    }

    try {
      const facts = await extractFacts(
        doc,
        this.extractorFn,
        this.extractorVersion
      );
      const added = await this.client.pushFacts(doc, facts);
      const report = IngestionReportSchema.parse({
        sourceId: doc.sourceId,
        status: "accepted",
        factsExtracted: facts.length,
        factsAdded: added,
        latencyMs: Date.now() - startMs,
      });
      this.onReport?.(report);
      return report;
    } catch (err) {
      const errorReport = IngestionReportSchema.parse({
        sourceId: doc.sourceId,
        status: "error",
        reason: err instanceof Error ? err.message : String(err),
        factsExtracted: 0,
        factsAdded: 0,
        latencyMs: Date.now() - startMs,
      });
      this.onReport?.(errorReport);
      return errorReport;
    }
  }

  /**
   * Logs which fact IDs the agent relied on for a given action,
   * enabling follow-up if a source is later rolled back.
   */
  recordActionUsage(actionId: string, factIdsUsed: string[]): ActionUsageLog {
    const entry = ActionUsageLogSchema.parse({
      actionId,
      factIdsUsed,
      timestamp: new Date().toISOString(),
    });
    this.usageLogs.push(entry);
    this.onActionUsage?.(entry);
    return entry;
  }

  getUsageLogs(): readonly ActionUsageLog[] {
    return this.usageLogs;
  }
}
