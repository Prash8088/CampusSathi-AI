import { useCallback, useEffect, useState } from "react";
import {
  BookOpen,
  CheckCircle2,
  FileText,
  FolderOpen,
  LayoutDashboard,
  Loader2,
  MessageSquare,
  Search,
  Share2,
  Sparkles,
  Upload,
  X,
} from "lucide-react";
import ChatInterface from "../components/ChatInterface";
import DocumentEditModal from "../components/DocumentEditModal";
import DocumentPreviewModal from "../components/DocumentPreviewModal";
import DocumentTable from "../components/DocumentTable";
import DocumentUploadModal from "../components/DocumentUploadModal";
import StatCard from "../components/StatCard";
import { useAuth } from "../context/AuthContext";
import { useDocumentPolling } from "../hooks/useDocumentPolling";
import DashboardLayout from "../layouts/DashboardLayout";
import { documentsApi, getApiErrorMessage, teacherApi } from "../services/api";

const NAV_ITEMS = [
  { id: "overview", label: "Faculty Overview", icon: LayoutDashboard },
  { id: "my-docs", label: "My Teaching Materials", icon: FolderOpen },
  { id: "university-docs", label: "Official & Shared Docs", icon: BookOpen },
  { id: "assistant", label: "Ask CampusSathi AI", icon: Sparkles },
];

export default function TeacherDashboardPage() {
  const { user } = useAuth();
  const [activeTab, setActiveTab] = useState("overview");
  const [dashboard, setDashboard] = useState(null);
  const [myDocuments, setMyDocuments] = useState([]);
  const [accessibleDocuments, setAccessibleDocuments] = useState([]);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [uploadOpen, setUploadOpen] = useState(false);
  const [editingDoc, setEditingDoc] = useState(null);
  const [previewDocId, setPreviewDocId] = useState(null);

  const loadData = useCallback(async () => {
    try {
      const [dash, mine, shared] = await Promise.all([
        teacherApi.getDashboard(),
        teacherApi.listDocuments({ scope: "mine", ...(search.trim() ? { search: search.trim() } : {}) }),
        teacherApi.listDocuments({ scope: "accessible", ...(search.trim() ? { search: search.trim() } : {}) }),
      ]);
      setDashboard(dash);
      setMyDocuments(mine);
      setAccessibleDocuments(shared);
    } catch (err) {
      setError(getApiErrorMessage(err, "Failed to load teacher dashboard."));
    } finally {
      setLoading(false);
    }
  }, [search]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleStatusUpdate = useCallback(
    (statusObj) => {
      setMyDocuments((prev) =>
        prev.map((d) =>
          d.id === statusObj.id
            ? {
                ...d,
                processing_status: statusObj.processing_status,
                extracted_text_status: statusObj.extracted_text_status,
                error_message: statusObj.error_message,
                page_count: statusObj.page_count,
                chunk_count: statusObj.chunk_count,
              }
            : d
        )
      );
      if (
        statusObj.processing_status === "Indexed successfully" ||
        statusObj.processing_status === "Failed"
      ) {
        teacherApi.getDashboard().then(setDashboard).catch(() => {});
      }
    },
    []
  );

  useDocumentPolling(myDocuments, handleStatusUpdate);

  const handleReprocess = async (doc) => {
    try {
      const updated = await documentsApi.reprocess(doc.id);
      setMyDocuments((prev) => prev.map((d) => (d.id === updated.id ? updated : d)));
    } catch (err) {
      setError(getApiErrorMessage(err, "Failed to reprocess document."));
    }
  };

  const handleDelete = async (doc) => {
    if (!window.confirm(`Delete "${doc.title}"? This will also remove it from AI search.`)) return;
    try {
      await teacherApi.deleteDocument(doc.id);
      setMyDocuments((prev) => prev.filter((d) => d.id !== doc.id));
      teacherApi.getDashboard().then(setDashboard).catch(() => {});
    } catch (err) {
      setError(getApiErrorMessage(err, "Failed to delete document."));
    }
  };

  return (
    <DashboardLayout
      navItems={NAV_ITEMS}
      activeTab={activeTab}
      onTabChange={setActiveTab}
      title="Faculty Workspace"
      subtitle={`Welcome, ${user?.name || "Professor"} — Upload subject notes, assignments, and query university knowledge`}
      headerAction={
        <button
          onClick={() => setUploadOpen(true)}
          className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-blue-600 text-white text-sm font-semibold hover:bg-blue-700 shadow-sm"
        >
          <Upload className="h-4 w-4" />
          Upload Material
        </button>
      }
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
          Loading faculty workspace...
        </div>
      ) : (
        <>
          {activeTab === "overview" && dashboard && (
            <div className="space-y-6">
              <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
                <StatCard
                  title="My Materials"
                  value={dashboard.total_my_documents}
                  subtitle={`${dashboard.indexed_my_documents} indexed · ${dashboard.failed_my_documents} failed`}
                  icon={FileText}
                  accent="blue"
                />
                <StatCard
                  title="Shared with Students"
                  value={dashboard.student_shared_documents}
                  subtitle="Visible to enrolled students"
                  icon={Share2}
                  accent="emerald"
                />
                <StatCard
                  title="Official Docs Accessible"
                  value={dashboard.accessible_official_documents}
                  subtitle="University regulations & circulars"
                  icon={CheckCircle2}
                  accent="indigo"
                />
                <StatCard
                  title="My AI Queries"
                  value={dashboard.total_questions}
                  subtitle="Questions asked to CampusSathi AI"
                  icon={MessageSquare}
                  accent="amber"
                />
              </div>

              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-bold text-slate-900">My Recent Teaching Materials</h3>
                  <button
                    onClick={() => setActiveTab("my-docs")}
                    className="text-xs font-semibold text-blue-600 hover:underline"
                  >
                    View all →
                  </button>
                </div>
                <DocumentTable
                  documents={myDocuments.slice(0, 5)}
                  canModify={(doc) => doc.uploaded_by === user?.id}
                  onPreview={(id) => setPreviewDocId(id)}
                  onEdit={(doc) => setEditingDoc(doc)}
                  onReprocess={handleReprocess}
                  onDelete={handleDelete}
                  emptyMessage="You haven't uploaded any teaching materials yet."
                />
              </div>
            </div>
          )}

          {activeTab === "my-docs" && (
            <div className="space-y-4">
              <div className="bg-white rounded-2xl border border-slate-200 p-4 flex items-center gap-3">
                <div className="relative flex-1">
                  <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    type="text"
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    placeholder="Search my notes, assignments, or subjects..."
                    className="w-full pl-9 pr-3 py-2 rounded-xl border border-slate-200 text-sm outline-none"
                  />
                </div>
              </div>
              <DocumentTable
                documents={myDocuments}
                canModify={true}
                onPreview={(id) => setPreviewDocId(id)}
                onEdit={(doc) => setEditingDoc(doc)}
                onReprocess={handleReprocess}
                onDelete={handleDelete}
                emptyMessage="Upload your first lecture notes, assignment, or reference PDF."
              />
            </div>
          )}

          {activeTab === "university-docs" && (
            <div className="space-y-4">
              <div className="bg-blue-50/70 border border-blue-200 rounded-2xl p-4 text-xs text-blue-900">
                Showing official university documents and peer faculty resources explicitly shared
                with teachers. Private resources belonging to other teachers are hidden.
              </div>
              <DocumentTable
                documents={accessibleDocuments}
                canModify={false}
                onPreview={(id) => setPreviewDocId(id)}
                emptyMessage="No official or shared faculty documents are currently available."
              />
            </div>
          )}

          {activeTab === "assistant" && (
            <ChatInterface
              onPreviewDocument={(id) => setPreviewDocId(id)}
              suggestedQuestions={[
                "Summarize the uploaded Data Structures notes.",
                "Explain the university examination regulations.",
                "What is the minimum attendance requirement?",
                "What are the key topics in Unit 3 of my uploaded notes?",
              ]}
            />
          )}
        </>
      )}

      <DocumentUploadModal
        isOpen={uploadOpen}
        onClose={() => setUploadOpen(false)}
        role="teacher"
        onSuccess={(created) => {
          setMyDocuments((prev) => [created, ...prev]);
          teacherApi.getDashboard().then(setDashboard).catch(() => {});
        }}
      />

      {editingDoc && (
        <DocumentEditModal
          document={editingDoc}
          role="teacher"
          onClose={() => setEditingDoc(null)}
          onSuccess={(updated) => {
            setMyDocuments((prev) => prev.map((d) => (d.id === updated.id ? updated : d)));
          }}
        />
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
