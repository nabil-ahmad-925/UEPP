import { fail, forward, isClient } from "@/lib/proxy";
export const dynamic = "force-dynamic";

export async function GET(req: Request) {
  return forward(req, "/documents");
}

export async function POST(req: Request) {
  if (!isClient(req)) return fail(403, "Forbidden");
  return forward(req, "/documents");
}
