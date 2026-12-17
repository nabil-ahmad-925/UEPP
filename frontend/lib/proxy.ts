import { SignJWT } from "jose";

const API = process.env.UEPP_API_URL ?? "http://127.0.0.1:8000";

async function token(): Promise<string> {
  const secret = new TextEncoder().encode(process.env.UEPP_SUPABASE_JWT_SECRET ?? "");
  return new SignJWT({ app_metadata: { tenant_id: process.env.UEPP_TENANT ?? "trial" } })
    .setProtectedHeader({ alg: "HS256" })
    .setSubject("local-user")
    .setAudience("authenticated")
    .setIssuer(process.env.UEPP_SUPABASE_JWT_ISSUER ?? "uepp-local-client")
    .setExpirationTime("5m")
    .sign(secret);
}

export function fail(status: number, message: string): Response {
  return Response.json({ error: { message } }, { status });
}

/** Forwards a request to the ingestion API with a freshly signed token. */
export async function forward(req: Request, path: string): Promise<Response> {
  const headers: Record<string, string> = { Authorization: `Bearer ${await token()}` };
  const contentType = req.headers.get("content-type");
  if (contentType) headers["Content-Type"] = contentType;
  const hasBody = ["POST", "PUT", "PATCH"].includes(req.method) && req.body !== null;
  try {
    const res = await fetch(API + path, {
      method: req.method,
      headers,
      body: hasBody ? req.body : undefined,
      // @ts-expect-error duplex is required to stream a request body
      duplex: hasBody ? "half" : undefined,
      cache: "no-store",
    });
    return new Response(res.body, {
      status: res.status,
      headers: { "Content-Type": res.headers.get("content-type") ?? "application/json", "Cache-Control": "no-store" },
    });
  } catch {
    return fail(502, "The ingestion API is not reachable");
  }
}

/** Blocks cross-site form posts: browsers cannot add this header from another origin. */
export function isClient(req: Request): boolean {
  return req.headers.get("x-uepp-client") === "1";
}
