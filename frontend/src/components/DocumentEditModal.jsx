import { useState } from "react";
import { AlertCircle, Loader2, X } from "lucide-react";
import {
  ADMIN_VISIBILITY_OPTIONS,
  DOCUMENT_TYPE_OPTIONS,
  TEACHER_VISIBILITY_OPTIONS,
} from "../utils/constants";
import { adminApi, getApiErrorMessage, teacherApi } from "../services/api";

export default function DocumentEditModal({ document, role, onClose, onSuccess }) {
  const isOfficial = Boolean(document?.is_official);
  const visibilityOptions = isOfficial ? ADMIN_VISIBILITY_OPTIONS : TEACHER_VISIBILITY_OPTIONS;

  const [title, setTitle] = useState(document?.title || "");
  const [documentType, setDocumentType] = useState(document?.document_type || "other");
  const [visibility, setVisibility] = useState(document?.visibility || "private");
  const [subject, setSubject] = useState(document?.subject || "");
  const [topic, setTopic] = useState(document?.topic || "");
  const [academicYear, setAcademicYear] = useState(document?.academic_year || "");
  const [semester, setSemester] = useState(document?.semester || "");
  const [description, setDescription] = useState(document?.description || "");
  const [replacementFile, setReplacementFile] = useState(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  if (!document) return null;

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSaving(true);
    setError("");
    try {
      const updater = role === "admin" ? adminApi.updateDocument : teacherApi.updateDocument;
      let updated;
      if (replacementFile) {
        const fd = new FormData();
        fd.append("file", replacementFile);
        fd.append("title", title.trim());
        fd.append("document_type", documentType);
        fd.append("visibility", visibility);
        fd.append("subject", subject.trim());
        fd.append("topic", topic.trim());
        fd.append("academic_year", academicYear.trim());
        fd.append("semester", semester.trim());
        fd.append("description", description.trim());
        updated = await updater(document.id, fd);
      } else {
        updated = await updater(document.id, {
          title: title.trim(),
          document_type: documentType,
          visibility,
          subject: subject.trim(),
          topic: topic.trim(),
          academic_year: academicYear.trim(),
          semester: semester.trim(),
          description: description.trim(),
        });
      }
      onSuccess?.(updated);
      onClose();
    } catch (err) {
      setError(getApiErrorMessage(err, "Failed to update document."));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-sm">
      <div className="bg-white rounded-2xl shadow-2xl max-w-xl w-full max-h-[90vh] overflow-y-auto border border-slate-200">
        <div className="flex items-center justify-between px-6 py-4 border-b border-slate-200">
          <div>
            <h3 className="text-lg font-bold text-slate-900">Edit Document</h3>
            <p className="text-xs text-slate-500">
              Metadata and visibility changes sync immediately with ChromaDB vector search.
            </p>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-6 space-y-4">
          {error && (
            <div className="flex items-start gap-2 p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-sm">
              <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Title</label>
            <input
              type="text"
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm focus:ring-2 focus:ring-blue-500 outline-none"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Category</label>
              <select
                value={documentType}
                onChange={(e) => setDocumentType(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm bg-white outline-none"
              >
                {DOCUMENT_TYPE_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Visibility</label>
              <select
                value={visibility}
                onChange={(e) => setVisibility(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm bg-white outline-none"
              >
                {visibilityOptions.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Subject</label>
              <input
                type="text"
                value={subject}
                onChange={(e) => setSubject(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Topic</label>
              <input
                type="text"
                value={topic}
                onChange={(e) => setTopic(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Academic Year</label>
              <input
                type="text"
                value={academicYear}
                onChange={(e) => setAcademicYear(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Semester</label>
              <input
                type="text"
                value={semester}
                onChange={(e) => setSemester(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm outline-none"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Description</label>
            <textarea
              rows={2}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm outline-none resize-none"
            />
          </div>

          <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200">
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Replace File (Optional — deletes old vectors & re-indexes)
            </label>
            <input
              type="file"
              accept=".pdf,.docx,.pptx,.txt"
              onChange={(e) => setReplacementFile(e.target.files?.[0] || null)}
              className="text-xs text-slate-600 file:mr-3 file:py-1.5 file:px-3 file:rounded-lg file:border-0 file:text-xs file:font-semibold file:bg-blue-50 file:text-blue-700 hover:file:bg-blue-100"
            />
          </div>

          <div className="flex justify-end gap-3 pt-2 border-t border-slate-100">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 rounded-xl text-sm font-medium text-slate-700 hover:bg-slate-100"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={saving}
              className="inline-flex items-center gap-2 px-5 py-2 rounded-xl text-sm font-semibold bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-60"
            >
              {saving && <Loader2 className="h-4 w-4 animate-spin" />}
              Save Changes
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
