import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  BarChart3,
  CheckCircle2,
  Database,
  FileText,
  FolderKanban,
  LayoutDashboard,
  Loader2,
  MessageSquare,
  Plus,
  Search,
  Sparkles,
  Upload,
  UserPlus,
  Users,
  X,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import ChatInterface from "../components/ChatInterface";
import DocumentEditModal from "../components/DocumentEditModal";
import DocumentPreviewModal from "../components/DocumentPreviewModal";
import DocumentTable from "../components/DocumentTable";
import DocumentUploadModal from "../components/DocumentUploadModal";
import StatCard from "../components/StatCard";
import { useDocumentPolling } from "../hooks/useDocumentPolling";
import DashboardLayout from "../layouts/DashboardLayout";
import { adminApi, documentsApi, getApiErrorMessage } from "../services/api";
import { DOCUMENT_TYPE_OPTIONS, formatDateTime } from "../utils/constants";

const PIE_COLORS = ["#10b981", "#3b82f6", "#f59e0b", "#ef4444", "#8b5cf6", "#64748b"];

const NAV_ITEMS = [
  { id: "overview", label: "Dashboard & Analytics", icon: LayoutDashboard },
  { id: "documents", label: "Knowledge Base", icon: FolderKanban },
  { id: "users", label: "Users & Roles", icon: Users },
  { id: "activity", label: "Activity Logs", icon: Activity },
  { id: "assistant", label: "Test AI Assistant", icon: Sparkles },
];

export default function AdminDashboardPage() {
  const [activeTab, setActiveTab] = useState("overview");
  const [dashboard, setDashboard] = useState(null);
  const [analytics, setAnalytics] = useState(null);
  const [documents, setDocuments] = useState([]);
  const [users, setUsers] = useState([]);
  const [activityLogs, setActivityLogs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  // Filters
  const [docSearch, setDocSearch] = useState("");
  const [docTypeFilter, setDocTypeFilter] = useState("");
  const [docStatusFilter, setDocStatusFilter] = useState("");
  const [userSearch, setUserSearch] = useState("");
  const [userRoleFilter, setUserRoleFilter] = useState("");

  // Modals
  const [uploadOpen, setUploadOpen] = useState(false);
  const [editingDoc, setEditingDoc] = useState(null);
  const [previewDocId, setPreviewDocId] = useState(null);
  const [createUserOpen, setCreateUserOpen] = useState(false);
  const [newUser, setNewUser] = useState({
    name: "",
    email: "",
    password: "",
    role: "teacher",
    department: "",
    semester: "",
  });
  const [creatingUser, setCreatingUser] = useState(false);

  const loadOverview = useCallback(async () => {
    try {
      const [dash, anal] = await Promise.all([
        adminApi.getDashboard(),
        adminApi.getAnalytics(),
      ]);
      setDashboard(dash);
      setAnalytics(anal);
    } catch (err) {
      setError(getApiErrorMessage(err, "Failed to load admin dashboard."));
    } finally {
      setLoading(false);
    }
  }, []);

  const loadDocuments = useCallback(async () => {
    try {
      const list = await adminApi.listDocuments({
        ...(docSearch.trim() ? { search: docSearch.trim() } : {}),
        ...(docTypeFilter ? { document_type: docTypeFilter } : {}),
        ...(docStatusFilter ? { status: docStatusFilter } : {}),
      });
      setDocuments(list);
    } catch (err) {
      setError(getApiErrorMessage(err, "Failed to load documents."));
    }
  }, [docSearch, docTypeFilter, docStatusFilter]);

  const loadUsers = useCallback(async () => {
    try {
      const list = await adminApi.listUsers({
        ...(userSearch.trim() ? { search: userSearch.trim() } : {}),
        ...(userRoleFilter ? { role: userRoleFilter } : {}),
      });
      setUsers(list);
    } catch (err) {
      setError(getApiErrorMessage(err, "Failed to load users."));
    }
  }, [userSearch, userRoleFilter]);

  const loadActivity = useCallback(async () => {
    try {
      const list = await adminApi.getActivityLogs(80);
      setActivityLogs(list);
    } catch (err) {
      setError(getApiErrorMessage(err, "Failed to load activity logs."));
    }
  }, []);

  useEffect(() => {
    loadOverview();
    loadDocuments();
  }, [loadOverview, loadDocuments]);

  useEffect(() => {
    if (activeTab === "users") loadUsers();
    if (activeTab === "activity") loadActivity();
  }, [activeTab, loadUsers, loadActivity]);

  const handleStatusUpdate = useCallback(
    (statusObj) => {
      setDocuments((prev) =>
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
        loadOverview();
      }
    },
    [loadOverview]
  );

  useDocumentPolling(documents, handleStatusUpdate);

  const handleReprocess = async (doc) => {
    try {
      const updated = await documentsApi.reprocess(doc.id);
      setDocuments((prev) => prev.map((d) => (d.id === updated.id ? updated : d)));
    } catch (err) {
      setError(getApiErrorMessage(err, "Failed to reprocess document."));
    }
  };

  const handleDeleteDoc = async (doc) => {
    if (!window.confirm(`Delete "${doc.title}" and remove all its indexed vectors?`)) return;
    try {
      await adminApi.deleteDocument(doc.id);
      setDocuments((prev) => prev.filter((d) => d.id !== doc.id));
      loadOverview();
    } catch (err) {
      setError(getApiErrorMessage(err, "Failed to delete document."));
    }
  };

  const handleToggleUserStatus = async (u) => {
    try {
      const updated = await adminApi.updateUserStatus(u.id, !u.is_active);
      setUsers((prev) => prev.map((item) => (item.id === updated.id ? updated : item)));
      loadOverview();
    } catch (err) {
      setError(getApiErrorMessage(err, "Failed to update user status."));
    }
  };

  const handleCreateUser = async (e) => {
    e.preventDefault();
    setCreatingUser(true);
    setError("");
    try {
      const created = await adminApi.createUser({
        ...newUser,
        department: newUser.department.trim() || null,
        semester: newUser.role === "student" ? newUser.semester.trim() || null : null,
      });
      setUsers((prev) => [created, ...prev]);
      setCreateUserOpen(false);
      setNewUser({
        name: "",
        email: "",
        password: "",
        role: "teacher",
        department: "",
        semester: "",
      });
      loadOverview();
    } catch (err) {
      setError(getApiErrorMessage(err, "Failed to create user."));
    } finally {
      setCreatingUser(false);
    }
  };

  return (
    <DashboardLayout
      navItems={NAV_ITEMS}
      activeTab={activeTab}
      onTabChange={setActiveTab}
      title="University Admin Console"
      subtitle="Manage official university knowledge base, faculty & student accounts, and RAG analytics"
      headerAction={
        <button
          onClick={() => setUploadOpen(true)}
          className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-blue-600 text-white text-sm font-semibold hover:bg-blue-700 shadow-sm transition-colors"
        >
          <Upload className="h-4 w-4" />
          Upload Official Document
        </button>
      }
    >
      {error && (
        <div className="mb-5 p-4 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-sm flex items-center justify-between">
          <span>{error}</span>
          <button onClick={() => setError("")} className="text-rose-500 hover:text-rose-800">
            <X className="h-4 w-4" />
          </button>
        </div>
      )}

      {loading ? (
        <div className="flex items-center justify-center py-24 text-slate-500">
          <Loader2 className="h-7 w-7 animate-spin text-blue-600 mr-2" />
          Loading admin console...
        </div>
      ) : (
        <>
          {activeTab === "overview" && dashboard && (
            <div className="space-y-6">
              <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
                <StatCard
                  title="Total Users"
                  value={dashboard.total_users}
                  subtitle={`${dashboard.total_teachers} teachers · ${dashboard.total_students} students`}
                  icon={Users}
                  accent="indigo"
                />
                <StatCard
                  title="Knowledge Documents"
                  value={dashboard.total_documents}
                  subtitle={`${dashboard.indexed_documents} indexed · ${dashboard.failed_documents} failed`}
                  icon={FileText}
                  accent="blue"
                />
                <StatCard
                  title="Indexed Vector Chunks"
                  value={dashboard.total_chunks}
                  subtitle={`${dashboard.processing_documents} currently processing`}
                  icon={Database}
                  accent="emerald"
                />
                <StatCard
                  title="AI Questions Answered"
                  value={dashboard.total_questions}
                  subtitle="Grounded RAG interactions"
                  icon={MessageSquare}
                  accent="amber"
                />
              </div>

              {analytics && (
                <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
                  <div className="lg:col-span-2 bg-white rounded-2xl border border-slate-200 p-5 shadow-sm">
                    <div className="flex items-center gap-2 mb-4">
                      <BarChart3 className="h-4 w-4 text-blue-600" />
                      <h3 className="text-sm font-bold text-slate-900">
                        7-Day Platform Activity (Questions vs. Document Uploads)
                      </h3>
                    </div>
                    <div className="h-64">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={analytics.daily_activity}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                          <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                          <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                          <Tooltip />
                          <Legend />
                          <Bar dataKey="questions" name="AI Questions" fill="#2563eb" radius={[4, 4, 0, 0]} />
                          <Bar dataKey="uploads" name="Doc Uploads" fill="#10b981" radius={[4, 4, 0, 0]} />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  </div>

                  <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm">
                    <div className="flex items-center gap-2 mb-4">
                      <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                      <h3 className="text-sm font-bold text-slate-900">
                        Documents by Indexing Status
                      </h3>
                    </div>
                    <div className="h-64">
                      {analytics.documents_by_status.length === 0 ? (
                        <div className="h-full flex items-center justify-center text-xs text-slate-400">
                          No documents uploaded yet.
                        </div>
                      ) : (
                        <ResponsiveContainer width="100%" height="100%">
                          <PieChart>
                            <Pie
                              data={analytics.documents_by_status}
                              dataKey="count"
                              nameKey="status"
                              cx="50%"
                              cy="50%"
                              outerRadius={75}
                              label
                            >
                              {analytics.documents_by_status.map((entry, index) => (
                                <Cell
                                  key={entry.status}
                                  fill={PIE_COLORS[index % PIE_COLORS.length]}
                                />
                              ))}
                            </Pie>
                            <Tooltip />
                            <Legend wrapperStyle={{ fontSize: "11px" }} />
                          </PieChart>
                        </ResponsiveContainer>
                      )}
                    </div>
                  </div>
                </div>
              )}

              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-bold text-slate-900">Recently Uploaded Documents</h3>
                  <button
                    onClick={() => setActiveTab("documents")}
                    className="text-xs font-semibold text-blue-600 hover:underline"
                  >
                    Manage all documents →
                  </button>
                </div>
                <DocumentTable
                  documents={documents.slice(0, 5)}
                  canModify={true}
                  onPreview={(id) => setPreviewDocId(id)}
                  onEdit={(doc) => setEditingDoc(doc)}
                  onReprocess={handleReprocess}
                  onDelete={handleDeleteDoc}
                />
              </div>
            </div>
          )}

          {activeTab === "documents" && (
            <div className="space-y-4">
              <div className="bg-white rounded-2xl border border-slate-200 p-4 flex flex-wrap items-center gap-3">
                <div className="relative flex-1 min-w-[220px]">
                  <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    type="text"
                    value={docSearch}
                    onChange={(e) => setDocSearch(e.target.value)}
                    placeholder="Search documents by title, subject, or filename..."
                    className="w-full pl-9 pr-3 py-2 rounded-xl border border-slate-200 text-sm focus:ring-2 focus:ring-blue-500 outline-none"
                  />
                </div>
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
                <select
                  value={docStatusFilter}
                  onChange={(e) => setDocStatusFilter(e.target.value)}
                  className="px-3 py-2 rounded-xl border border-slate-200 text-sm bg-white outline-none"
                >
                  <option value="">All Statuses</option>
                  <option value="Indexed successfully">Indexed successfully</option>
                  <option value="Processing">Processing</option>
                  <option value="Failed">Failed</option>
                </select>
              </div>

              <DocumentTable
                documents={documents}
                canModify={true}
                onPreview={(id) => setPreviewDocId(id)}
                onEdit={(doc) => setEditingDoc(doc)}
                onReprocess={handleReprocess}
                onDelete={handleDeleteDoc}
                emptyMessage="No documents match your filters. Upload an official university document to get started."
              />
            </div>
          )}

          {activeTab === "users" && (
            <div className="space-y-4">
              <div className="bg-white rounded-2xl border border-slate-200 p-4 flex flex-wrap items-center justify-between gap-3">
                <div className="flex flex-wrap items-center gap-3 flex-1">
                  <div className="relative flex-1 min-w-[220px]">
                    <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                    <input
                      type="text"
                      value={userSearch}
                      onChange={(e) => setUserSearch(e.target.value)}
                      placeholder="Search users by name, email, or department..."
                      className="w-full pl-9 pr-3 py-2 rounded-xl border border-slate-200 text-sm outline-none"
                    />
                  </div>
                  <select
                    value={userRoleFilter}
                    onChange={(e) => setUserRoleFilter(e.target.value)}
                    className="px-3 py-2 rounded-xl border border-slate-200 text-sm bg-white outline-none"
                  >
                    <option value="">All Roles</option>
                    <option value="admin">Admin</option>
                    <option value="teacher">Teacher</option>
                    <option value="student">Student</option>
                  </select>
                </div>
                <button
                  onClick={() => setCreateUserOpen(true)}
                  className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-slate-900 text-white text-sm font-semibold hover:bg-slate-800"
                >
                  <UserPlus className="h-4 w-4" />
                  Add User
                </button>
              </div>

              <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-x-auto">
                <table className="w-full text-left border-collapse">
                  <thead>
                    <tr className="bg-slate-50 border-b border-slate-200 text-[11px] font-bold uppercase tracking-wider text-slate-500">
                      <th className="py-3.5 px-5">User</th>
                      <th className="py-3.5 px-4">Role</th>
                      <th className="py-3.5 px-4">Department / Sem</th>
                      <th className="py-3.5 px-4">Status</th>
                      <th className="py-3.5 px-4">Joined</th>
                      <th className="py-3.5 px-5 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 text-sm">
                    {users.map((u) => (
                      <tr key={u.id} className="hover:bg-slate-50/70">
                        <td className="py-3.5 px-5">
                          <p className="font-semibold text-slate-900">{u.name}</p>
                          <p className="text-xs text-slate-500">{u.email}</p>
                        </td>
                        <td className="py-3.5 px-4">
                          <span className="px-2.5 py-1 rounded-full text-xs font-semibold capitalize bg-slate-100 text-slate-700">
                            {u.role}
                          </span>
                        </td>
                        <td className="py-3.5 px-4 text-xs text-slate-600">
                          {u.department || "—"} {u.semester ? `· ${u.semester}` : ""}
                        </td>
                        <td className="py-3.5 px-4">
                          <span
                            className={`px-2.5 py-1 rounded-full text-xs font-semibold ${
                              u.is_active
                                ? "bg-emerald-50 text-emerald-700"
                                : "bg-rose-50 text-rose-700"
                            }`}
                          >
                            {u.is_active ? "Active" : "Suspended"}
                          </span>
                        </td>
                        <td className="py-3.5 px-4 text-xs text-slate-500">
                          {formatDateTime(u.created_at)}
                        </td>
                        <td className="py-3.5 px-5 text-right">
                          <button
                            onClick={() => handleToggleUserStatus(u)}
                            className={`px-3 py-1.5 rounded-lg text-xs font-semibold border transition-colors ${
                              u.is_active
                                ? "border-rose-200 text-rose-700 hover:bg-rose-50"
                                : "border-emerald-200 text-emerald-700 hover:bg-emerald-50"
                            }`}
                          >
                            {u.is_active ? "Deactivate" : "Activate"}
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {activeTab === "activity" && (
            <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="bg-slate-50 border-b border-slate-200 text-[11px] font-bold uppercase tracking-wider text-slate-500">
                    <th className="py-3.5 px-5">Timestamp</th>
                    <th className="py-3.5 px-4">Actor</th>
                    <th className="py-3.5 px-4">Action</th>
                    <th className="py-3.5 px-5">Details</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-sm">
                  {activityLogs.map((log) => (
                    <tr key={log.id} className="hover:bg-slate-50/70">
                      <td className="py-3 px-5 text-xs text-slate-500 whitespace-nowrap">
                        {formatDateTime(log.timestamp)}
                      </td>
                      <td className="py-3 px-4 text-xs">
                        <span className="font-semibold text-slate-800">
                          {log.user_name || log.user_id}
                        </span>
                        {log.user_role && (
                          <span className="ml-1.5 px-2 py-0.5 rounded bg-slate-100 text-slate-600 capitalize">
                            {log.user_role}
                          </span>
                        )}
                      </td>
                      <td className="py-3 px-4">
                        <span className="px-2 py-0.5 rounded text-xs font-mono font-semibold bg-blue-50 text-blue-700">
                          {log.action}
                        </span>
                      </td>
                      <td className="py-3 px-5 text-xs text-slate-600">{log.details || "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {activeTab === "assistant" && (
            <ChatInterface onPreviewDocument={(id) => setPreviewDocId(id)} />
          )}
        </>
      )}

      <DocumentUploadModal
        isOpen={uploadOpen}
        onClose={() => setUploadOpen(false)}
        role="admin"
        onSuccess={(created) => {
          setDocuments((prev) => [created, ...prev]);
          loadOverview();
        }}
      />

      {editingDoc && (
        <DocumentEditModal
          document={editingDoc}
          role="admin"
          onClose={() => setEditingDoc(null)}
          onSuccess={(updated) => {
            setDocuments((prev) => prev.map((d) => (d.id === updated.id ? updated : d)));
            loadOverview();
          }}
        />
      )}

      {previewDocId && (
        <DocumentPreviewModal
          documentId={previewDocId}
          onClose={() => setPreviewDocId(null)}
        />
      )}

      {createUserOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-sm">
          <div className="bg-white rounded-2xl shadow-2xl max-w-md w-full border border-slate-200 p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-lg font-bold text-slate-900">Provision User Account</h3>
              <button
                onClick={() => setCreateUserOpen(false)}
                className="p-1.5 rounded-lg text-slate-400 hover:bg-slate-100"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <form onSubmit={handleCreateUser} className="space-y-3">
              <input
                type="text"
                required
                placeholder="Full Name"
                value={newUser.name}
                onChange={(e) => setNewUser((u) => ({ ...u, name: e.target.value }))}
                className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm outline-none"
              />
              <input
                type="email"
                required
                placeholder="Email"
                value={newUser.email}
                onChange={(e) => setNewUser((u) => ({ ...u, email: e.target.value }))}
                className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm outline-none"
              />
              <input
                type="password"
                required
                minLength={8}
                placeholder="Password (min 8 chars)"
                value={newUser.password}
                onChange={(e) => setNewUser((u) => ({ ...u, password: e.target.value }))}
                className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm outline-none"
              />
              <select
                value={newUser.role}
                onChange={(e) => setNewUser((u) => ({ ...u, role: e.target.value }))}
                className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm bg-white outline-none"
              >
                <option value="teacher">Teacher</option>
                <option value="student">Student</option>
                <option value="admin">Admin</option>
              </select>
              <input
                type="text"
                placeholder="Department (optional)"
                value={newUser.department}
                onChange={(e) => setNewUser((u) => ({ ...u, department: e.target.value }))}
                className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm outline-none"
              />
              {newUser.role === "student" && (
                <input
                  type="text"
                  placeholder="Semester (optional)"
                  value={newUser.semester}
                  onChange={(e) => setNewUser((u) => ({ ...u, semester: e.target.value }))}
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm outline-none"
                />
              )}
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setCreateUserOpen(false)}
                  className="px-4 py-2 rounded-xl text-sm font-medium text-slate-600 hover:bg-slate-100"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={creatingUser}
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-blue-600 text-white text-sm font-semibold hover:bg-blue-700"
                >
                  {creatingUser ? <Loader2 className="h-4 w-4 animate-spin" /> : <Plus className="h-4 w-4" />}
                  Create Account
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </DashboardLayout>
  );
}
