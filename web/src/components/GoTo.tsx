import Link from "next/link";

/** A "go and do it" button for empty states and hints: takes you straight to where the missing thing is done. */
export default function GoTo({ href, children, primary = false }: { href: string; children: React.ReactNode; primary?: boolean }) {
  return (
    <Link href={href}
      className={`inline-flex items-center gap-1 whitespace-nowrap rounded-lg px-3 py-1.5 text-sm transition ${primary
        ? "bg-accent font-semibold text-ink hover:opacity-90"
        : "border border-rise/50 text-rise hover:bg-rise/10"}`}>
      {children} <span aria-hidden>→</span>
    </Link>
  );
}
