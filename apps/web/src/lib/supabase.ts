import { createBrowserClient } from "@supabase/ssr";
import type { SupabaseClient } from "@supabase/supabase-js";

const AUTH_PROVIDER = (process.env.NEXT_PUBLIC_AUTH_PROVIDER || "local_jwt").trim().toLowerCase();
const SUPABASE_URL = (process.env.NEXT_PUBLIC_SUPABASE_URL || "").trim();
const SUPABASE_ANON_KEY = (process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY || "").trim();

let _client: SupabaseClient | null = null;

export function getPublicAuthProvider(): string {
  return AUTH_PROVIDER;
}

export function isSupabaseClientConfigured(): boolean {
  return AUTH_PROVIDER === "supabase" && Boolean(SUPABASE_URL && SUPABASE_ANON_KEY);
}

/**
 * Browser Supabase SSR client using public anon key only (never service-role keys).
 * @supabase/ssr persists session chunks in cookies rather than localStorage so
 * Next.js middleware and server rendering can validate/refresh sessions securely.
 */
export function getSupabaseBrowserClient(): SupabaseClient | null {
  if (!isSupabaseClientConfigured()) {
    return null;
  }
  if (!_client) {
    _client = createBrowserClient(SUPABASE_URL, SUPABASE_ANON_KEY, {
      isSingleton: true,
    });
  }
  return _client;
}
