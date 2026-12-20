import { Eye, FileText, Pencil, RefreshCw, Trash2 } from "lucide-react";
import { VISIBILITY_LABELS, formatDateTime, formatFileSize } from "../utils/constants";
import StatusBadge from "./StatusBadge";

export default function DocumentTable({
  documents,
  canModify,
  onPreview,
  onEdit,
  onReprocess,
  onDelete,
  emptyMessage = "No documents found.",
}) {
  if (!documents || documents.length === 0) {
    return (
      <div className="bg-white rounded-2xl border border-slate-200 p-12 text-center">
        <FileText className="h-10 w-10 text-slate-300 mx-auto mb-3" />
        <p className="text-sm font-medium text-slate-600">{emptyMessage}</p>
      </div>
    );
  }

  return (
    <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
      <div className="overflow-x-auto">
        <table className="w-full text-left border-collapse">
          <thead>
            <tr className="bg-slate-50/80 border-b border-slate-200 text-[11px] font-bold uppercase tracking-wider text-slate-500">
              <th className="py-3.5 px-5">Document</th>
              <th className="py-3.5 px-4">Category & Meta</th>
              <th className="py-3.5 px-4">Visibility</th>
              <th className="py-3.5 px-4">Indexing Status</th>
              <th className="py-3.5 px-4">Chunks / Pages</th>
              <th className="py-3.5 px-4">Uploaded</th>
              <th className="py-3.5 px-5 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 text-sm">
            {documents.map((doc) => {
              const editable = typeof canModify === "function" ? canModify(doc) : Boolean(canModify);
              return (
                <tr key={doc.id} className="hover:bg-slate-50/70 transition-colors">
                  <td className="py-4 px-5 max-w-xs">
                    <div className="flex items-start gap-3">
                      <div className="p-2 rounded-lg bg-blue-50 text-blue-600 shrink-0 mt-0.5">
                        <FileText className="h-4 w-4" />
                      </div>
                      <div className="min-w-0">
                        <p className="font-semibold text-slate-900 truncate">{doc.title}</p>
                        <p className="text-xs text-slate-500 truncate">
                          {doc.original_filename} · {doc.file_type?.toUpperCase()} ·{" "}
                          {formatFileSize(doc.file_size_bytes)}
                        </p>
                        {doc.error_message && doc.processing_status === "Failed" && (
                          <p className="text-xs text-rose-600 mt-1 line-clamp-2">
                            {doc.error_message}
                          </p>
                        )}
                      </div>
                    </div>
                  </td>

                  <td className="py-4 px-4">
                    <span className="inline-block px-2 py-0.5 rounded-md text-xs font-medium bg-slate-100 text-slate-700 capitalize">
                      {(doc.document_type || "other").replace(/_/g, " ")}
                    </span>
                    {doc.subject && (
                      <p className="text-xs text-slate-600 mt-1 font-medium">{doc.subject}</p>
                    )}
                    {doc.semester && (
                      <p className="text-[11px] text-slate-400">Sem: {doc.semester}</p>
                    )}
                  </td>

                  <td className="py-4 px-4">
                    <span
                      className={`inline-flex px-2.5 py-1 rounded-full text-xs font-semibold ${
                        doc.is_official
                          ? "bg-indigo-50 text-indigo-700 border border-indigo-200"
                          : "bg-sky-50 text-sky-700 border border-sky-200"
                      }`}
                    >
                      {VISIBILITY_LABELS[doc.visibility] || doc.visibility}
                    </span>
                  </td>

                  <td className="py-4 px-4">
                    <StatusBadge
                      status={doc.processing_status}
                      errorMessage={doc.error_message}
                    />
                  </td>

                  <td className="py-4 px-4 text-xs text-slate-600">
                    <span className="font-semibold text-slate-800">{doc.chunk_count ?? 0}</span> chunks
                    <br />
                    <span className="text-slate-400">{doc.page_count ?? 0} pages</span>
                  </td>

                  <td className="py-4 px-4 text-xs text-slate-500 whitespace-nowrap">
                    {formatDateTime(doc.uploaded_at)}
                    {doc.uploader_name && (
                      <p className="text-[11px] text-slate-400">by {doc.uploader_name}</p>
                    )}
                  </td>

                  <td className="py-4 px-5 text-right">
                    <div className="inline-flex items-center gap-1">
                      <button
                        onClick={() => onPreview?.(doc.id)}
                        title="Preview extracted text & download"
                        className="p-1.5 rounded-lg text-slate-500 hover:text-blue-600 hover:bg-blue-50 transition-colors"
                      >
                        <Eye className="h-4 w-4" />
                      </button>

                      {editable && (
                        <>
                          <button
                            onClick={() => onEdit?.(doc)}
                            title="Edit metadata or replace file"
                            className="p-1.5 rounded-lg text-slate-500 hover:text-indigo-600 hover:bg-indigo-50 transition-colors"
                          >
                            <Pencil className="h-4 w-4" />
                          </button>
                          <button
                            onClick={() => onReprocess?.(doc)}
                            title="Reprocess & re-index"
                            className="p-1.5 rounded-lg text-slate-500 hover:text-amber-600 hover:bg-amber-50 transition-colors"
                          >
                            <RefreshCw className="h-4 w-4" />
                          </button>
                          <button
                            onClick={() => onDelete?.(doc)}
                            title="Delete document"
                            className="p-1.5 rounded-lg text-slate-500 hover:text-rose-600 hover:bg-rose-50 transition-colors"
                          >
                            <Trash2 className="h-4 w-4" />
                          </button>
                        </>
                      )}
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
