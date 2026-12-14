import { NextResponse, type NextRequest } from "next/server";
import { createServerClient } from "@supabase/ssr";

const AUTH_PROVIDER = (process.env.NEXT_PUBLIC_AUTH_PROVIDER || "local_jwt").trim().toLowerCase();
const SUPABASE_URL = (process.env.NEXT_PUBLIC_SUPABASE_URL || "").trim();
const SUPABASE_ANON_KEY = (process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY || "").trim();

export async function middleware(request: NextRequest) {
  const { pathname, search } = request.nextUrl;

  if (pathname.startsWith("/auth") || pathname.startsWith("/_next") || pathname === "/favicon.ico") {
    return NextResponse.next({ request });
  }

  let response = NextResponse.next({ request });
  let hasSupabaseUser = false;

  if (AUTH_PROVIDER === "supabase" && SUPABASE_URL && SUPABASE_ANON_KEY) {
    const supabase = createServerClient(SUPABASE_URL, SUPABASE_ANON_KEY, {
      cookies: {
        getAll() {
          return request.cookies.getAll();
        },
        setAll(cookiesToSet) {
          cookiesToSet.forEach(({ name, value }) => request.cookies.set(name, value));
          response = NextResponse.next({ request });
          cookiesToSet.forEach(({ name, value, options }) =>
            response.cookies.set(name, value, options)
          );
        },
      },
    });
    const {
      data: { user },
    } = await supabase.auth.getUser();
    hasSupabaseUser = Boolean(user);
  }

  const hasBackendCookie = request.cookies.has("ai_sales_access_token");

  if (!hasSupabaseUser && !hasBackendCookie) {
    const rewriteUrl = new URL(`/auth?next=${encodeURIComponent(`${pathname}${search}`)}`, request.url);
    return NextResponse.rewrite(rewriteUrl);
  }

  return response;
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico|.*\\.(?:svg|png|jpg|jpeg|gif|webp)$).*)"],
};
