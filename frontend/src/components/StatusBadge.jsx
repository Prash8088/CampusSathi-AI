import { AlertCircle, CheckCircle2, Clock, Loader2 } from "lucide-react";
import { IN_PROGRESS_STATUSES } from "../utils/constants";

export default function StatusBadge({ status, errorMessage }) {
  if (status === "Indexed successfully") {
    return (
      <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
        <CheckCircle2 className="h-3.5 w-3.5" />
        Indexed successfully
      </span>
    );
  }

  if (status === "Failed") {
    return (
      <span
        title={errorMessage || "Indexing failed"}
        className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-rose-50 text-rose-700 border border-rose-200 cursor-help"
      >
        <AlertCircle className="h-3.5 w-3.5" />
        Failed
      </span>
    );
  }

  if (IN_PROGRESS_STATUSES.has(status)) {
    return (
      <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-amber-50 text-amber-700 border border-amber-200">
        <Loader2 className="h-3.5 w-3.5 animate-spin" />
        {status}
      </span>
    );
  }

  return (
    <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-slate-100 text-slate-700 border border-slate-200">
      <Clock className="h-3.5 w-3.5" />
      {status || "Unknown"}
    </span>
  );
}
