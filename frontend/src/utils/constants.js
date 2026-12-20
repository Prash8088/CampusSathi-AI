export const DOCUMENT_TYPE_OPTIONS = [
  { value: "regulation", label: "University Regulation" },
  { value: "syllabus", label: "Syllabus" },
  { value: "academic_calendar", label: "Academic Calendar" },
  { value: "notice", label: "Official Notice" },
  { value: "exam_notification", label: "Exam Notification" },
  { value: "attendance_policy", label: "Attendance Policy" },
  { value: "scholarship", label: "Scholarship Information" },
  { value: "placement", label: "Placement Information" },
  { value: "subject_notes", label: "Subject Notes" },
  { value: "study_material", label: "Study Material" },
  { value: "assignment", label: "Assignment" },
  { value: "reference_pdf", label: "Reference PDF" },
  { value: "teaching_resource", label: "Teaching Resource" },
  { value: "other", label: "Other" },
];

export const ADMIN_VISIBILITY_OPTIONS = [
  { value: "official_public", label: "Official Public (Students, Teachers & Admin)" },
  { value: "admin_only", label: "Admin Only (Internal Administration)" },
];

export const TEACHER_VISIBILITY_OPTIONS = [
  { value: "private", label: "Private (Only Me & Admin)" },
  { value: "students_only", label: "Students Only (My Students & Me)" },
  { value: "teachers_only", label: "Teachers Only (Faculty Shared)" },
  { value: "students_and_teachers", label: "Students & Teachers (Campus Academic)" },
];

export const VISIBILITY_LABELS = {
  official_public: "Official Public",
  admin_only: "Admin Only",
  private: "Private",
  students_only: "Shared with Students",
  teachers_only: "Shared with Teachers",
  students_and_teachers: "Students & Teachers",
};

export const IN_PROGRESS_STATUSES = new Set([
  "Uploaded",
  "Processing",
  "Extracting text",
  "Generating embeddings",
  "Indexing",
]);

export function formatDateTime(isoString) {
  if (!isoString) return "—";
  const d = new Date(isoString);
  return d.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatFileSize(bytes) {
  if (!bytes) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  let idx = 0;
  let value = bytes;
  while (value >= 1024 && idx < units.length - 1) {
    value /= 1024;
    idx += 1;
  }
  return `${value.toFixed(idx === 0 ? 0 : 1)} ${units[idx]}`;
}
