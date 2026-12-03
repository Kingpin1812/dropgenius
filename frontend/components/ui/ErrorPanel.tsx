import { BUTTON_SECONDARY } from "@/lib/ui";

export function ErrorPanel({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center justify-between gap-3 rounded-[14px] bg-danger-tint px-4 py-3 text-callout text-danger"
    >
      <span className="min-w-0 break-words">{message}</span>
      {onRetry && (
        <button type="button" onClick={onRetry} className={BUTTON_SECONDARY}>
          Retry
        </button>
      )}
    </div>
  );
}
