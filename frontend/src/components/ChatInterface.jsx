import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  BookOpen,
  Check,
  Copy,
  FileText,
  Loader2,
  MessageSquarePlus,
  Search,
  Send,
  Sparkles,
  Trash2,
} from "lucide-react";
import { aiApi, getApiErrorMessage } from "../services/api";
import { formatDateTime } from "../utils/constants";

const DEFAULT_SUGGESTED_QUESTIONS = [
  "What is the minimum attendance requirement?",
  "Explain the university examination regulations.",
  "What is the MCA first-semester syllabus?",
  "What documents are required for a scholarship?",
  "Summarize the uploaded Data Structures notes.",
  "What is the assignment submission deadline according to the uploaded document?",
];

export default function ChatInterface({ onPreviewDocument, suggestedQuestions }) {
  const suggestions = suggestedQuestions || DEFAULT_SUGGESTED_QUESTIONS;

  const [sessions, setSessions] = useState([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [activeSessionId, setActiveSessionId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [loadingSessions, setLoadingSessions] = useState(true);
  const [loadingMessages, setLoadingMessages] = useState(false);
  const [error, setError] = useState("");
  const [copiedId, setCopiedId] = useState(null);

  const bottomRef = useRef(null);

  const loadSessions = useCallback(async (search = "") => {
    try {
      const list = await aiApi.listSessions(search);
      setSessions(list);
    } catch {
      // keep existing sessions on transient error
    } finally {
      setLoadingSessions(false);
    }
  }, []);

  useEffect(() => {
    const timer = setTimeout(() => {
      loadSessions(searchQuery);
    }, 250);
    return () => clearTimeout(timer);
  }, [searchQuery, loadSessions]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streaming]);

  const selectSession = async (sessionId) => {
    setActiveSessionId(sessionId);
    setError("");
    setLoadingMessages(true);
    try {
      const detail = await aiApi.getSession(sessionId);
      setMessages(detail.messages || []);
    } catch (err) {
      setError(getApiErrorMessage(err, "Unable to load conversation."));
    } finally {
      setLoadingMessages(false);
    }
  };

  const handleNewChat = () => {
    setActiveSessionId(null);
    setMessages([]);
    setError("");
  };

  const handleDeleteSession = async (sessionId, evt) => {
    evt?.stopPropagation();
    try {
      await aiApi.deleteSession(sessionId);
      setSessions((prev) => prev.filter((s) => s.id !== sessionId));
      if (activeSessionId === sessionId) {
        handleNewChat();
      }
    } catch (err) {
      setError(getApiErrorMessage(err, "Failed to delete conversation."));
    }
  };

  const handleCopy = async (id, text) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedId(id);
      setTimeout(() => setCopiedId(null), 1800);
    } catch {
      // clipboard unavailable
    }
  };

  const sendMessage = async (questionText) => {
    const clean = (questionText ?? input).trim();
    if (!clean || streaming) return;

    setInput("");
    setError("");
    setStreaming(true);

    const tempId = `temp-${Date.now()}`;
    const optimisticTurn = {
      id: tempId,
      question: clean,
      answer: "",
      found_relevant_context: true,
      retrieved_sources: [],
      created_at: new Date().toISOString(),
      isStreaming: true,
    };

    setMessages((prev) => [...prev, optimisticTurn]);

    try {
      await aiApi.streamChat(
        {
          question: clean,
          session_id: activeSessionId,
        },
        {
          onToken: (tokenChunk) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempId ? { ...m, answer: (m.answer || "") + tokenChunk } : m
              )
            );
          },
          onDone: (meta) => {
            setActiveSessionId(meta.session_id);
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempId
                  ? {
                      ...m,
                      id: meta.message_id,
                      found_relevant_context: meta.found_relevant_context,
                      retrieved_sources: meta.sources || [],
                      created_at: meta.created_at || m.created_at,
                      isStreaming: false,
                    }
                  : m
              )
            );
            loadSessions(searchQuery);
          },
          onError: (errMsg) => {
            setError(errMsg);
            setMessages((prev) => prev.filter((m) => m.id !== tempId));
          },
        }
      );
    } catch (err) {
      setError(err?.message || "Failed to receive response from CampusSathi AI.");
      setMessages((prev) => prev.filter((m) => m.id !== tempId));
    } finally {
      setStreaming(false);
    }
  };

  return (
    <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden grid grid-cols-1 lg:grid-cols-12 min-h-[640px] max-h-[calc(100vh-11rem)]">
      {/* Chat History Sidebar */}
      <div className="lg:col-span-4 xl:col-span-3 border-b lg:border-b-0 lg:border-r border-slate-200 flex flex-col bg-slate-50/70 max-h-64 lg:max-h-full">
        <div className="p-3.5 border-b border-slate-200 space-y-2.5">
          <button
            onClick={handleNewChat}
            className="w-full flex items-center justify-center gap-2 px-3.5 py-2.5 rounded-xl bg-blue-600 text-white text-sm font-semibold hover:bg-blue-700 shadow-sm transition-colors"
          >
            <MessageSquarePlus className="h-4 w-4" />
            New Conversation
          </button>
          <div className="relative">
            <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search chat history..."
              className="w-full pl-9 pr-3 py-2 rounded-xl border border-slate-200 bg-white text-xs focus:ring-2 focus:ring-blue-500 outline-none"
            />
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-2.5 space-y-1">
          {loadingSessions ? (
            <div className="flex items-center justify-center py-8 text-slate-400 text-xs">
              <Loader2 className="h-4 w-4 animate-spin mr-2" />
              Loading history...
            </div>
          ) : sessions.length === 0 ? (
            <p className="text-center py-8 px-3 text-xs text-slate-400">
              {searchQuery ? "No matching conversations." : "No previous conversations yet."}
            </p>
          ) : (
            sessions.map((sess) => {
              const active = sess.id === activeSessionId;
              return (
                <div
                  key={sess.id}
                  onClick={() => selectSession(sess.id)}
                  className={`group flex items-center justify-between gap-2 px-3 py-2.5 rounded-xl cursor-pointer transition-colors ${
                    active
                      ? "bg-blue-50 border border-blue-200 text-blue-900"
                      : "hover:bg-white border border-transparent text-slate-700"
                  }`}
                >
                  <div className="min-w-0 flex-1">
                    <p className="text-xs font-semibold truncate">{sess.title}</p>
                    <p className="text-[11px] text-slate-400 mt-0.5">
                      {sess.message_count} msg(s) · {formatDateTime(sess.updated_at)}
                    </p>
                  </div>
                  <button
                    onClick={(e) => handleDeleteSession(sess.id, e)}
                    title="Delete conversation"
                    className="opacity-0 group-hover:opacity-100 p-1 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition-all"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              );
            })
          )}
        </div>
      </div>

      {/* Main Conversation Pane */}
      <div className="lg:col-span-8 xl:col-span-9 flex flex-col min-h-0 bg-white">
        <div className="px-5 py-3 border-b border-slate-200 flex items-center justify-between gap-2 bg-white">
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-blue-600" />
            <span className="text-sm font-bold text-slate-800">CampusSathi RAG Assistant</span>
            <span className="hidden sm:inline-block text-xs text-slate-400">
              · Grounded in authorized university documents
            </span>
          </div>
          {activeSessionId && (
            <button
              onClick={(e) => handleDeleteSession(activeSessionId, e)}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-medium text-slate-500 hover:text-rose-600 hover:bg-rose-50"
            >
              <Trash2 className="h-3.5 w-3.5" />
              Clear Chat
            </button>
          )}
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-6 bg-slate-50/40">
          {loadingMessages ? (
            <div className="flex items-center justify-center py-16 text-slate-500">
              <Loader2 className="h-6 w-6 animate-spin text-blue-600 mr-2" />
              Loading messages...
            </div>
          ) : messages.length === 0 ? (
            <div className="max-w-2xl mx-auto py-8 text-center space-y-6">
              <div className="h-14 w-14 rounded-2xl bg-blue-50 border border-blue-100 text-blue-600 flex items-center justify-center mx-auto">
                <BookOpen className="h-7 w-7" />
              </div>
              <div>
                <h3 className="text-lg font-bold text-slate-900">
                  Ask anything from your University Knowledge Base
                </h3>
                <p className="text-sm text-slate-500 mt-1">
                  Answers are retrieved directly from official university PDFs and authorized
                  faculty notes, complete with document & page citations.
                </p>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-left">
                {suggestions.map((q) => (
                  <button
                    key={q}
                    onClick={() => sendMessage(q)}
                    className="p-3 rounded-xl border border-slate-200 bg-white hover:border-blue-400 hover:bg-blue-50/40 text-xs font-medium text-slate-700 transition-all shadow-sm"
                  >
                    {q}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((turn) => (
              <div key={turn.id} className="space-y-3">
                {/* User Question */}
                <div className="flex justify-end">
                  <div className="max-w-[85%] sm:max-w-[75%] bg-blue-600 text-white px-4 py-3 rounded-2xl rounded-br-sm shadow-sm text-sm leading-relaxed">
                    {turn.question}
                  </div>
                </div>

                {/* Assistant Answer */}
                <div className="flex justify-start">
                  <div className="max-w-[92%] sm:max-w-[85%] bg-white border border-slate-200 rounded-2xl rounded-bl-sm p-4 shadow-sm space-y-3">
                    <div className="flex items-center justify-between gap-2">
                      <span className="inline-flex items-center gap-1.5 text-xs font-bold text-blue-700">
                        <Sparkles className="h-3.5 w-3.5" />
                        CampusSathi AI
                      </span>
                      {!turn.isStreaming && turn.answer && (
                        <button
                          onClick={() => handleCopy(turn.id, turn.answer)}
                          className="inline-flex items-center gap-1 text-[11px] font-medium text-slate-400 hover:text-slate-700"
                        >
                          {copiedId === turn.id ? (
                            <>
                              <Check className="h-3 w-3 text-emerald-600" />
                              Copied
                            </>
                          ) : (
                            <>
                              <Copy className="h-3 w-3" />
                              Copy
                            </>
                          )}
                        </button>
                      )}
                    </div>

                    <div className="text-sm text-slate-800 whitespace-pre-wrap leading-relaxed">
                      {turn.answer || (
                        <span className="inline-flex items-center gap-2 text-slate-400">
                          <Loader2 className="h-4 w-4 animate-spin" />
                          Searching documents & generating answer...
                        </span>
                      )}
                    </div>

                    {/* Citations */}
                    {turn.retrieved_sources && turn.retrieved_sources.length > 0 && (
                      <div className="pt-3 border-t border-slate-100 space-y-2">
                        <p className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
                          Supporting Sources ({turn.retrieved_sources.length})
                        </p>
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                          {turn.retrieved_sources.map((src, idx) => (
                            <div
                              key={`${src.document_id}-${src.page_number}-${idx}`}
                              className="p-3 rounded-xl bg-slate-50 border border-slate-200/80 text-xs space-y-1.5"
                            >
                              <div className="flex items-start justify-between gap-2">
                                <div className="flex items-center gap-1.5 font-semibold text-slate-800 min-w-0">
                                  <FileText className="h-3.5 w-3.5 text-blue-600 shrink-0" />
                                  <span className="truncate">{src.document_name}</span>
                                </div>
                                <span className="px-1.5 py-0.5 rounded bg-blue-100 text-blue-800 text-[10px] font-bold shrink-0">
                                  Page {src.page_number || 1}
                                </span>
                              </div>
                              {src.section_heading && (
                                <p className="text-[11px] font-medium text-slate-600 truncate">
                                  {src.section_heading}
                                </p>
                              )}
                              <p className="text-[11px] text-slate-500 line-clamp-3">
                                {src.excerpt}
                              </p>
                              <div className="flex items-center justify-between pt-1">
                                <span className="text-[10px] text-slate-400">
                                  Match: {(src.similarity_score * 100).toFixed(0)}%
                                </span>
                                {onPreviewDocument && (
                                  <button
                                    onClick={() => onPreviewDocument(src.document_id)}
                                    className="text-[11px] font-semibold text-blue-600 hover:underline"
                                  >
                                    Open Document
                                  </button>
                                )}
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              </div>
            ))
          )}
          <div ref={bottomRef} />
        </div>

        {error && (
          <div className="mx-4 mb-2 flex items-center gap-2 p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <form
          onSubmit={(e) => {
            e.preventDefault();
            sendMessage();
          }}
          className="p-4 border-t border-slate-200 bg-white flex items-center gap-3"
        >
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask a question about regulations, syllabus, notes, or assignments..."
            disabled={streaming}
            className="flex-1 px-4 py-3 rounded-xl border border-slate-300 text-sm focus:ring-2 focus:ring-blue-500 focus:border-blue-500 outline-none disabled:bg-slate-50"
          />
          <button
            type="submit"
            disabled={streaming || !input.trim()}
            className="inline-flex items-center gap-2 px-5 py-3 rounded-xl bg-blue-600 text-white text-sm font-semibold hover:bg-blue-700 disabled:opacity-50 shadow-sm transition-colors"
          >
            {streaming ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Send className="h-4 w-4" />
            )}
            <span className="hidden sm:inline">Ask AI</span>
          </button>
        </form>
      </div>
    </div>
  );
}
