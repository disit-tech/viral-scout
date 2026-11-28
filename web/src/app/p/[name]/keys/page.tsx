import { notFound } from "next/navigation";
import { isLocal, loadProfile, profileNames } from "@/lib/data";
import BusinessSetup from "@/components/BusinessSetup";

export async function generateStaticParams() {
  return (await profileNames()).map((name) => ({ name }));
}

export async function generateMetadata({ params }: { params: Promise<{ name: string }> }) {
  return { title: `Keys · ${(await params).name}` };
}

export const dynamic = "force-dynamic";

export default async function KeysPage({ params }: { params: Promise<{ name: string }> }) {
  const { name } = await params;
  if (!(await loadProfile(name))) notFound();
  if (!isLocal) {
    return (
      <div className="rounded-xl border border-dashed border-line p-8 text-center text-sm text-muted">
        Keys are managed on the local dashboard (<code className="text-text">cd web &amp;&amp; npm run dev</code>), never on the published site.
      </div>
    );
  }
  return <BusinessSetup profile={name} />;
}
