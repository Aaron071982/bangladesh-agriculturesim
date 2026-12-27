import Link from "next/link";

export default function NotFound() {
  return (
    <div className="max-w-xl">
      <h1 className="text-2xl font-semibold">Page not found</h1>
      <p className="mt-2 text-slate-700">The page or record you requested does not exist.</p>
      <Link href="/" className="mt-4 inline-block text-brand-700 underline">
        Return to the national overview
      </Link>
    </div>
  );
}
