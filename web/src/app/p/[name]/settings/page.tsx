import { notFound } from "next/navigation";
import { isLocal } from "@/lib/data";
import { runCli } from "@/lib/cli";
import type { ProfileFields } from "@/lib/types";
import SettingsForm from "@/components/SettingsForm";
import BrandLook, { type Brand } from "@/components/BrandLook";
import DeleteBusiness from "@/components/DeleteBusiness";

export const dynamic = "force-dynamic";

export async function generateMetadata({ params }: { params: Promise<{ name: string }> }) {
  return { title: `Settings · ${(await params).name}` };
}

export default async function SettingsPage({ params }: { params: Promise<{ name: string }> }) {
  const { name } = await params;
  if (!/^[\w.-]+$/.test(name)) notFound();
  if (!isLocal) {
    return (
      <div className="rounded-xl border border-dashed border-line p-8 text-center text-muted">
        Settings are edited on the local dashboard (they write <code className="text-text">profiles/{name}.yaml</code> on your PC).
      </div>
    );
  }
  const r = await runCli(["profile", name, "get"]);
  let data: ProfileFields | null = null;
  try { data = JSON.parse(r.output.split("\n").filter((l) => l.startsWith("{")).pop() ?? ""); } catch { /* below */ }
  if (!data || "error" in (data as object)) {
    return (
      <div className="rounded-xl border border-dashed border-line p-8 text-center text-muted">
        Couldn&apos;t read <code className="text-text">profiles/{name}.yaml</code>: {(data as { error?: string } | null)?.error ?? r.output.slice(-300)}
      </div>
    );
  }
  // The brand look (colors + fonts from the business's website): read here so the section shows at once.
  const br = await runCli(["video", name, "brand", "--json"], undefined, 240_000);
  let brand: Brand | null = null;
  try { brand = JSON.parse(br.output.split("\n").filter((l) => l.startsWith("{")).pop() ?? ""); } catch { /* the section shows "no website yet" */ }
  return (
    <div className="space-y-6">
      <SettingsForm initial={data} beforeNav={[{ id: "brand", title: "Brand look" }]}
        before={<BrandLook name={name} initial={brand} fields={data.fields} />} />
      <DeleteBusiness name={name} />
    </div>
  );
}
