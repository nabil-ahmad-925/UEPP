import { fail, forward } from "@/lib/proxy";
export const dynamic = "force-dynamic";
const ID = /^[0-9a-fA-F-]{36}$/;
export async function GET(req: Request, ctx: { params: Promise<{ id: string }> }) {
  const { id } = await ctx.params;
  if (!ID.test(id)) return fail(404, "Not found");
  return forward(req, `/documents/${id}/nodes${new URL(req.url).search}`);
}
