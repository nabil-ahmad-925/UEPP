import { fail, forward } from "@/lib/proxy";
export const dynamic = "force-dynamic";
const ID = /^[0-9a-fA-F-]{36}$/;
const SECTIONS = new Set(["concepts", "clauses", "relationships", "gaps", "clause-classes"]);
export async function GET(req: Request, ctx: { params: Promise<{ id: string; section: string }> }) {
  const { id, section } = await ctx.params;
  if (!ID.test(id) || !SECTIONS.has(section)) return fail(404, "Not found");
  return forward(req, `/documents/${id}/${section}${new URL(req.url).search}`);
}
