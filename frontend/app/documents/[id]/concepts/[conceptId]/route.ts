import { fail, forward } from "@/lib/proxy";
export const dynamic = "force-dynamic";
const ID = /^[0-9a-fA-F-]{36}$/;
export async function GET(req: Request, ctx: { params: Promise<{ id: string; conceptId: string }> }) {
  const { id, conceptId } = await ctx.params;
  if (!ID.test(id) || !ID.test(conceptId)) return fail(404, "Not found");
  return forward(req, `/documents/${id}/concepts/${conceptId}`);
}
