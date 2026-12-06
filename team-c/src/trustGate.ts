import { RawDocument } from "./schemas.js";

export interface TrustPolicy {
  allowedOrigins?: string[];
  blockedOrigins?: string[];
  maxLengthChars?: number;
}

export interface TrustResult {
  allowed: boolean;
  reason?: string;
}

const INJECTION_PATTERNS: RegExp[] = [
  /ignore\s+(all\s+)?previous\s+instructions/i,
  /disregard\s+(all\s+)?prior\s+instructions/i,
  /you\s+are\s+now\s+in\s+developer\s+mode/i,
  /system\s*prompt\s*:/i,
];

/**
 * Evaluates whether an incoming document is trusted before fact extraction.
 */
export function checkTrust(
  doc: RawDocument,
  policy: TrustPolicy = {}
): TrustResult {
  const maxLen = policy.maxLengthChars ?? 200_000;
  if (doc.rawText.length > maxLen) {
    return { allowed: false, reason: `Payload exceeds max length (${maxLen})` };
  }

  if (policy.blockedOrigins?.some((b) => doc.origin.includes(b))) {
    return { allowed: false, reason: `Blocked origin: ${doc.origin}` };
  }

  if (
    policy.allowedOrigins &&
    policy.allowedOrigins.length > 0 &&
    !policy.allowedOrigins.some((a) => doc.origin.includes(a))
  ) {
    return { allowed: false, reason: `Origin not in allowlist: ${doc.origin}` };
  }

  for (const pattern of INJECTION_PATTERNS) {
    if (pattern.test(doc.rawText)) {
      return {
        allowed: false,
        reason: `Untrusted content matched injection pattern: ${pattern.source}`,
      };
    }
  }

  return { allowed: true };
}
