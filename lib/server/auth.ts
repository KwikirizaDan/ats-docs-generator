import { createHash, timingSafeEqual } from "node:crypto";

const sha256 = (value: string) => createHash("sha256").update(value).digest();

/** Constant-time comparison. An unset secret never matches. */
export function secretMatches(given: string | null, secret: string | undefined): boolean {
  if (!secret) return false;
  return timingSafeEqual(sha256(given ?? ""), sha256(secret));
}

export function bearerMatches(headers: Headers, secret: string | undefined): boolean {
  if (!secret) return false;
  return secretMatches(headers.get("authorization"), `Bearer ${secret}`);
}
