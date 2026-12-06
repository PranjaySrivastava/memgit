import { ExtractedFact, ExtractedFactSchema, RawDocument } from "./schemas.js";

export interface RawClaimCandidate {
  claim: string;
  quote: string;
}

export type ClaimExtractorFn = (
  rawText: string
) => Promise<RawClaimCandidate[]> | RawClaimCandidate[];

export const DEFAULT_EXTRACTOR_VERSION = "ts-rule-v1.0";

/**
 * Default deterministic extractor that splits non-empty sentences as candidate facts.
 * Replace or wrap with an LLM structured-output extractor in production.
 */
export function defaultSentenceExtractor(rawText: string): RawClaimCandidate[] {
  return rawText
    .split(/(?<=[.!?])\s+|\r?\n+/)
    .map((s) => s.trim())
    .filter((s) => s.length > 0)
    .map((sentence) => ({
      claim: sentence,
      quote: sentence,
    }));
}

/**
 * Extracts facts from a RawDocument and resolves exact character spans in rawText
 * so non-deterministic ("fuzzy") extractions remain auditable.
 */
export async function extractFacts(
  doc: RawDocument,
  extractorFn: ClaimExtractorFn = defaultSentenceExtractor,
  extractorVersion: string = DEFAULT_EXTRACTOR_VERSION
): Promise<ExtractedFact[]> {
  const candidates = await extractorFn(doc.rawText);
  const results: ExtractedFact[] = [];

  for (const candidate of candidates) {
    const spanStart = doc.rawText.indexOf(candidate.quote);
    if (spanStart === -1) {
      continue;
    }
    const spanEnd = spanStart + candidate.quote.length;
    results.push(
      ExtractedFactSchema.parse({
        claim: candidate.claim,
        extractorVersion,
        spanStart,
        spanEnd,
        quote: candidate.quote,
      })
    );
  }

  return results;
}
