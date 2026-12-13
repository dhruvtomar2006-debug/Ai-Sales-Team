import { createClient, type SupabaseClient } from "@supabase/supabase-js";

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
 * Browser Supabase client using public anon key only (never service-role keys).
 * persistSession is disabled so JWTs are never stored in browser localStorage;
 * FastAPI binds validated tokens to an HttpOnly cookie session instead.
 */
export function getSupabaseBrowserClient(): SupabaseClient | null {
  if (!isSupabaseClientConfigured()) {
    return null;
  }
  if (!_client) {
    _client = createClient(SUPABASE_URL, SUPABASE_ANON_KEY, {
      auth: {
        persistSession: false,
        autoRefreshToken: false,
        detectSessionInUrl: false,
      },
    });
  }
  return _client;
}
