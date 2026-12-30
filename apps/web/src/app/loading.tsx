export default function Loading() {
  return (
    <div className="space-y-6" aria-busy="true" aria-label="Loading workspace">
      <div className="space-y-2">
        <div className="bd-shimmer h-8 w-64 rounded-md" />
        <div className="bd-shimmer h-4 w-full max-w-2xl rounded-md" />
      </div>
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        <div className="bd-shimmer h-36 rounded-xl border border-border-warm" />
        <div className="bd-shimmer h-36 rounded-xl border border-border-warm" />
        <div className="bd-shimmer h-36 rounded-xl border border-border-warm" />
      </div>
      <div className="bd-shimmer h-80 rounded-xl border border-border-warm" />
    </div>
  );
}
