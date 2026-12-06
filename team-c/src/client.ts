import { ExtractedFact, RawDocument } from "./schemas.js";

export interface MemoryClientConfig {
  baseUrl: string;
  fetchImpl?: typeof fetch;
}

export interface AddFactPayload {
  claim: string;
  source_id: string;
  source_type: RawDocument["sourceType"];
  origin: string;
  extractor_version: string;
  span_start: number;
  span_end: number;
  quote: string;
}

/**
 * HTTP client for communicating with Team B's provenance & memory API.
 */
export class MemoryApiClient {
  private readonly baseUrl: string;
  private readonly fetchFn: typeof fetch;

  constructor(config: MemoryClientConfig) {
    let baseUrl = config.baseUrl;
    while (baseUrl.endsWith("/")) {
      baseUrl = baseUrl.slice(0, -1);
    }
    this.baseUrl = baseUrl;
    this.fetchFn = config.fetchImpl ?? fetch;
  }

  async pushFact(doc: RawDocument, fact: ExtractedFact): Promise<void> {
    const payload: AddFactPayload = {
      claim: fact.claim,
      source_id: doc.sourceId,
      source_type: doc.sourceType,
      origin: doc.origin,
      extractor_version: fact.extractorVersion,
      span_start: fact.spanStart,
      span_end: fact.spanEnd,
      quote: fact.quote,
    };

    const res = await this.fetchFn(`${this.baseUrl}/facts`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    if (!res.ok) {
      throw new Error(`Failed to add fact (${res.status} ${res.statusText})`);
    }
  }

  async pushFacts(doc: RawDocument, facts: ExtractedFact[]): Promise<number> {
    let added = 0;
    for (const fact of facts) {
      await this.pushFact(doc, fact);
      added++;
    }
    return added;
  }

  async getFacts(): Promise<unknown> {
    const res = await this.fetchFn(`${this.baseUrl}/facts`);
    if (!res.ok) {
      throw new Error(`Failed to fetch facts (${res.status} ${res.statusText})`);
    }
    return res.json();
  }
}
