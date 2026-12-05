import { GitBranch, ShieldCheck } from "lucide-react";

export default function Home() {
  return (
    <main className="flex flex-1 items-center justify-center p-8">
      <section className="w-full max-w-lg rounded-card border border-subtle bg-surface p-6">
        <div className="flex items-center gap-2">
          <GitBranch className="h-5 w-5 text-accent" aria-hidden />
          <h1 className="text-lg font-semibold">MemGit Web Cockpit</h1>
        </div>
        <p className="mt-2 text-secondary">
          Version-controlled, tamper-evident memory for AI agents.
        </p>
        <p className="mt-4 flex items-center gap-2 font-mono text-xs text-verified">
          <ShieldCheck className="h-4 w-4" aria-hidden />
          Scaffold ready
        </p>
      </section>
    </main>
  );
}
