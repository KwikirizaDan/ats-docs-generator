export default function Home() {
  return (
    <div className="flex flex-1 flex-col items-center justify-center bg-zinc-50 p-8 font-sans dark:bg-black">
      <main className="w-full max-w-3xl rounded-2xl border border-black/[.08] bg-white p-10 dark:border-white/[.145] dark:bg-black">
        <h1 className="text-3xl font-semibold tracking-tight text-black dark:text-zinc-50">
          ATS Docs Generator
        </h1>
        <p className="mt-2 text-lg leading-8 text-zinc-600 dark:text-zinc-400">
          API for generating ATS-friendly PDF, DOCX and HTML documents from HTML
          templates. Integrates with Telegram and Make.com.
        </p>
        <div className="mt-8 flex flex-col gap-3 font-mono text-sm">
          <code className="rounded bg-black/[.06] px-3 py-2 dark:bg-white/[.08]">
            GET /api/health
          </code>
          <code className="rounded bg-black/[.06] px-3 py-2 dark:bg-white/[.08]">
            GET /api/templates?category=cv|cl
          </code>
          <code className="rounded bg-black/[.06] px-3 py-2 dark:bg-white/[.08]">
            GET/POST /api/documents · GET/PUT/DELETE /api/documents/:id
          </code>
          <code className="rounded bg-black/[.06] px-3 py-2 dark:bg-white/[.08]">
            POST /api/generate → JSON with file download URL (PDF | DOCX | HTML)
          </code>
          <code className="rounded bg-black/[.06] px-3 py-2 dark:bg-white/[.08]">
            GET/DELETE /api/files/:id
          </code>
          <code className="rounded bg-black/[.06] px-3 py-2 dark:bg-white/[.08]">
            POST /api/ai/generate → CV or cover-letter data via DeepSeek (AI)
          </code>
          <code className="rounded bg-black/[.06] px-3 py-2 dark:bg-white/[.08]">
            POST /api/telegram/webhook · POST/GET /api/telegram/set-webhook
          </code>
        </div>
        <div className="mt-6 text-sm text-zinc-600 dark:text-zinc-400">
          <p>
            Telegram bot: <span className="font-mono">npm run bot</span> (long
            polling) or register the webhook URL with Telegram.
          </p>
        </div>
      </main>
    </div>
  );
}