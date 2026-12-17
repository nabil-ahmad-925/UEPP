import { fail, forward, isClient } from "@/lib/proxy";
export const dynamic = "force-dynamic";
const ID = /^[0-9a-fA-F-]{36}$/;

type Params = { params: Promise<{ id: string; clauseId: string }> };

async function relay(req: Request, ctx: Params) {
  const { id, clauseId } = await ctx.params;
  if (!ID.test(id) || !ID.test(clauseId)) return fail(404, "Not found");
  if (!isClient(req)) return fail(403, "Forbidden");
  return forward(req, `/documents/${id}/clauses/${clauseId}/decision`);
}

export const PUT = relay;
export const DELETE = relay;
