import Link from "next/link";

export default function NotFound() {
  return (
    <main className="mx-auto flex max-w-xl flex-col gap-4 px-4 py-16">
      <h1 className="text-2xl font-semibold tracking-tight">Not found</h1>
      <p className="text-stone-700">This page or order does not exist, or it was opened in another browser.</p>
      <Link href="/" className="font-medium underline underline-offset-2">Back to the shop</Link>
    </main>
  );
}
