import { useCallback, useEffect, useState } from "react";
import {
  BookOpen,
  FileText,
  GraduationCap,
  Loader2,
  MessageSquare,
  Search,
  Sparkles,
  X,
} from "lucide-react";
import ChatInterface from "../components/ChatInterface";
import DocumentPreviewModal from "../components/DocumentPreviewModal";
import DocumentTable from "../components/DocumentTable";
import StatCard from "../components/StatCard";
import { useAuth } from "../context/AuthContext";
import DashboardLayout from "../layouts/DashboardLayout";
import { getApiErrorMessage, studentApi } from "../services/api";
import { DOCUMENT_TYPE_OPTIONS } from "../utils/constants";

const NAV_ITEMS = [
  { id: "assistant", label: "CampusSathi AI Chat", icon: Sparkles },
  { id: "library", label: "University Library", icon: BookOpen },
];

export default function StudentDashboardPage() {
  const { user } = useAuth();
  const [activeTab, setActiveTab] = useState("assistant");
  const [dashboard, setDashboard] = useState(null);
  const [documents, setDocuments] = useState([]);
  const [search, setSearch] = useState("");
  const [docTypeFilter, setDocTypeFilter] = useState("");
  const [sourceFilter, setSourceFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [previewDocId, setPreviewDocId] = useState(null);

  const loadData = useCallback(async () => {
    try {
      const [dash, docs] = await Promise.all([
        studentApi.getDashboard(),
        studentApi.listDocuments({
          ...(search.trim() ? { search: search.trim() } : {}),
          ...(docTypeFilter ? { document_type: docTypeFilter } : {}),
          ...(sourceFilter ? { source: sourceFilter } : {}),
        }),
      ]);
      setDashboard(dash);
      setDocuments(docs);
    } catch (err) {
      setError(getApiErrorMessage(err, "Failed to load student dashboard."));
    } finally {
      setLoading(false);
    }
  }, [search, docTypeFilter, sourceFilter]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  return (
    <DashboardLayout
      navItems={NAV_ITEMS}
      activeTab={activeTab}
      onTabChange={setActiveTab}
      title="Student Learning Portal"
      subtitle={`Welcome, ${user?.name || "Student"} — Ask verified questions from official university rules & faculty notes`}
    >
      {error && (
        <div className="mb-5 p-4 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-sm flex items-center justify-between">
          <span>{error}</span>
          <button onClick={() => setError("")}>
            <X className="h-4 w-4" />
          </button>
        </div>
      )}

      {loading ? (
        <div className="flex items-center justify-center py-24 text-slate-500">
          <Loader2 className="h-7 w-7 animate-spin text-blue-600 mr-2" />
          Loading student portal...
        </div>
      ) : (
        <div className="space-y-6">
          {dashboard && (
            <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
              <StatCard
                title="Official University Docs"
                value={dashboard.accessible_official_documents}
                subtitle="Regulations, syllabus, notices"
                icon={GraduationCap}
                accent="indigo"
              />
              <StatCard
                title="Faculty Study Resources"
                value={dashboard.accessible_teacher_documents}
                subtitle="Notes, assignments, references"
                icon={FileText}
                accent="blue"
              />
              <StatCard
                title="Questions Asked"
                value={dashboard.total_questions}
                subtitle="Source-cited AI answers"
                icon={MessageSquare}
                accent="emerald"
              />
              <StatCard
                title="Saved Conversations"
                value={dashboard.total_chat_sessions}
                subtitle="Searchable chat history"
                icon={Sparkles}
                accent="amber"
              />
            </div>
          )}

          {activeTab === "assistant" && (
            <ChatInterface onPreviewDocument={(id) => setPreviewDocId(id)} />
          )}

          {activeTab === "library" && (
            <div className="space-y-4">
              <div className="bg-white rounded-2xl border border-slate-200 p-4 flex flex-wrap items-center gap-3">
                <div className="relative flex-1 min-w-[220px]">
                  <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    type="text"
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    placeholder="Search regulations, syllabus, subjects, or notes..."
                    className="w-full pl-9 pr-3 py-2 rounded-xl border border-slate-200 text-sm outline-none"
                  />
                </div>
                <select
                  value={sourceFilter}
                  onChange={(e) => setSourceFilter(e.target.value)}
                  className="px-3 py-2 rounded-xl border border-slate-200 text-sm bg-white outline-none"
                >
                  <option value="">All Sources</option>
                  <option value="official">Official University</option>
                  <option value="teacher">Teacher Resources</option>
                </select>
                <select
                  value={docTypeFilter}
                  onChange={(e) => setDocTypeFilter(e.target.value)}
                  className="px-3 py-2 rounded-xl border border-slate-200 text-sm bg-white outline-none"
                >
                  <option value="">All Categories</option>
                  {DOCUMENT_TYPE_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </div>

              <DocumentTable
                documents={documents}
                canModify={false}
                onPreview={(id) => setPreviewDocId(id)}
                emptyMessage="No indexed university or faculty documents are available yet."
              />
            </div>
          )}
        </div>
      )}

      {previewDocId && (
        <DocumentPreviewModal
          documentId={previewDocId}
          onClose={() => setPreviewDocId(null)}
        />
      )}
    </DashboardLayout>
  );
}
