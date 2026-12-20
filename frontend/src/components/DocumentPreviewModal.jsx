import { useEffect, useState } from "react";
import { Download, FileText, Loader2, X } from "lucide-react";
import { documentsApi, getApiErrorMessage } from "../services/api";
import StatusBadge from "./StatusBadge";

export default function DocumentPreviewModal({ documentId, onClose }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [downloading, setDownloading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!documentId) return;
    setLoading(true);
    setError("");
    documentsApi
      .preview(documentId)
      .then((res) => setData(res))
      .catch((err) => setError(getApiErrorMessage(err, "Unable to load document preview.")))
      .finally(() => setLoading(false));
  }, [documentId]);

  if (!documentId) return null;

  const handleDownload = async () => {
    if (!data) return;
    setDownloading(true);
    try {
      const blob = await documentsApi.downloadBlob(documentId);
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = data.original_filename || `${data.title}.${data.file_type}`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      setError(getApiErrorMessage(err, "Download failed."));
    } finally {
      setDownloading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-sm">
      <div className="bg-white rounded-2xl shadow-2xl max-w-4xl w-full max-h-[90vh] flex flex-col border border-slate-200">
        <div className="flex items-center justify-between px-6 py-4 border-b border-slate-200">
          <div className="flex items-center gap-3 min-w-0">
            <div className="p-2 rounded-xl bg-blue-50 text-blue-600 shrink-0">
              <FileText className="h-5 w-5" />
            </div>
            <div className="min-w-0">
              <h3 className="text-base font-bold text-slate-900 truncate">
                {data?.title || "Document Preview"}
              </h3>
              <div className="flex items-center gap-2 mt-0.5 flex-wrap">
                {data && (
                  <>
                    <span className="text-xs text-slate-500">
                      {data.original_filename} · {data.page_count} page(s)
                    </span>
                    <StatusBadge status={data.processing_status} />
                  </>
                )}
              </div>
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {data && (
              <button
                onClick={handleDownload}
                disabled={downloading}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold bg-slate-900 text-white hover:bg-slate-800 disabled:opacity-60"
              >
                {downloading ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Download className="h-3.5 w-3.5" />
                )}
                Download Original
              </button>
            )}
            <button
              onClick={onClose}
              className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100"
            >
              <X className="h-5 w-5" />
            </button>
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-6 space-y-5 bg-slate-50">
          {loading ? (
            <div className="flex flex-col items-center justify-center py-16 text-slate-500">
              <Loader2 className="h-7 w-7 animate-spin text-blue-600 mb-2" />
              <p className="text-sm">Loading extracted pages...</p>
            </div>
          ) : error ? (
            <div className="p-4 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-sm">
              {error}
            </div>
          ) : data?.pages?.length === 0 ? (
            <div className="text-center py-12 text-slate-500 text-sm">
              No extracted text pages are available for preview yet.
            </div>
          ) : (
            data.pages.map((page) => (
              <div
                key={page.page_number}
                className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm"
              >
                <div className="flex items-center justify-between gap-2 pb-2.5 mb-3 border-b border-slate-100">
                  <span className="text-xs font-bold uppercase tracking-wider text-blue-700 bg-blue-50 px-2.5 py-1 rounded-md">
                    Page {page.page_number}
                  </span>
                  {page.heading && (
                    <span className="text-xs font-semibold text-slate-600 truncate">
                      {page.heading}
                    </span>
                  )}
                </div>
                <pre className="whitespace-pre-wrap font-sans text-sm text-slate-700 leading-relaxed">
                  {page.text}
                </pre>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
