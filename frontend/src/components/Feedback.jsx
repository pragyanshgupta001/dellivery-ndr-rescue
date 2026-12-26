import {
  LoaderCircle,
  AlertTriangle,
  Inbox,
} from "lucide-react";

export function LoadingState({
  message = "Loading data...",
}) {
  return (
    <div
      className="feedback"
      role="status"
    >
      <LoaderCircle
        size={26}
        className="spin"
      />

      <p>{message}</p>
    </div>
  );
}

export function ErrorState({
  message,
  onRetry,
}) {
  return (
    <div
      className="feedback feedback-error"
      role="alert"
    >
      <AlertTriangle size={26} />

      <strong>Unable to load data</strong>

      <p>{message}</p>

      {onRetry && (
        <button
          className="btn btn-secondary"
          onClick={onRetry}
        >
          Try again
        </button>
      )}
    </div>
  );
}

export function EmptyState({
  message = "No records found.",
}) {
  return (
    <div className="feedback">
      <Inbox size={28} />
      <p>{message}</p>
    </div>
  );
}