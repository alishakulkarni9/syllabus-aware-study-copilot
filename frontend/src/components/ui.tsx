// Small shared UI pieces and Tailwind class strings, so every page looks the same.
// Colours: `brand-*` is defined once in globals.css.

export const primaryButton =
  "rounded-lg bg-brand-600 px-4 py-2 text-sm font-medium text-white hover:bg-brand-700 disabled:cursor-not-allowed disabled:opacity-50";

export const secondaryButton =
  "rounded-lg border border-stone-300 bg-white px-4 py-2 text-sm font-medium hover:bg-stone-50";

export const input =
  "mt-1 block w-full rounded-lg border border-stone-300 bg-white px-3 py-2 outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100";

export const card = "rounded-xl border border-stone-200 bg-white shadow-sm";

export function ErrorBox({ message }: { message: string }) {
  return (
    <p className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
      {message}
    </p>
  );
}

export function formatDate(isoDate: string): string {
  return new Date(`${isoDate}T00:00:00`).toLocaleDateString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}
