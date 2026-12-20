import { useEffect } from "react";
import { documentsApi } from "../services/api";
import { IN_PROGRESS_STATUSES } from "../utils/constants";

/**
 * Automatically polls documents that are currently in-flight through the ingestion
 * pipeline until they reach "Indexed successfully" or "Failed".
 */
export function useDocumentPolling(documents, onDocumentStatusUpdated) {
  useEffect(() => {
    const pending = (documents || []).filter((d) =>
      IN_PROGRESS_STATUSES.has(d.processing_status)
    );
    if (pending.length === 0) return undefined;

    const timer = setInterval(async () => {
      try {
        const updates = await Promise.all(
          pending.map((doc) => documentsApi.getStatus(doc.id).catch(() => null))
        );
        updates.forEach((statusObj) => {
          if (statusObj && onDocumentStatusUpdated) {
            onDocumentStatusUpdated(statusObj);
          }
        });
      } catch {
        // ignore transient polling failure
      }
    }, 2000);

    return () => clearInterval(timer);
  }, [documents, onDocumentStatusUpdated]);
}
