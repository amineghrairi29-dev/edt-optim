import { NextResponse, type NextRequest } from "next/server";

/** Session cookie names (the __Host- one in HTTPS and on localhost, see backend sessions). */
const SESSION_COOKIES = ["__Host-edt_session", "edt_session"];

/**
 * A page asked without a session cookie goes to the login page first. Only the cookie's
 * presence is checked here: the API checks the session itself, and a page whose session
 * expired is sent to the login page by its first 401 (client.ts).
 */
export function proxy(request: NextRequest) {
  if (SESSION_COOKIES.some((name) => request.cookies.has(name))) return NextResponse.next();
  const { pathname, search } = request.nextUrl;
  const login = new URL("/login", request.url);
  if (pathname !== "/") login.searchParams.set("next", pathname + search);
  return NextResponse.redirect(login);
}

export const config = {
  // Not the API (it answers 401 itself), the assets, nor the pages open without a session.
  // Public timetable pages (/p/<token>) are for students, who have no account.
  matcher: ["/((?!api/|_next/|p/|login|invite|reset|robots\\.txt|icon\\.svg|favicon\\.ico).*)"],
};
