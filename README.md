# CampusSathi AI

**A Role-Based Intelligent University Assistance System Using Generative AI, Large Language Models, and Retrieval-Augmented Generation (RAG).**

CampusSathi AI centralizes official university knowledge (regulations, syllabi, academic calendars, examination notifications, scholarship rules) and faculty teaching resources (subject notes, assignments, reference PDFs) into an automatically indexed, permission-aware RAG knowledge base powered by **FastAPI**, **MongoDB**, **Sentence Transformers (`all-MiniLM-L6-v2`)**, **ChromaDB**, **Google Gemini**, and **React + Tailwind CSS**.

---

## Core Architecture & Pipeline

**Upload → Extract → Clean → Chunk → Embed → Index → Retrieve → Generate Answer → Cite Sources**

1. **Upload & Security Validation**: Validates file extension (`.pdf`, `.docx`, `.pptx`, `.txt`), MIME type, magic-byte file headers, file size limits, and SHA-256 duplicate hashes before persisting to `backend/uploads/`.
2. **Text Extraction & Cleaning**: Uses **PyMuPDF** (with OCR detection/pytesseract fallback for scanned PDFs), **python-docx**, and **python-pptx** to extract page-indexed text while stripping repeated headers/footers and preserving section headings.
3. **Chunking & Embeddings**: Splits text into configurable overlapping chunks (`850` tokens / `120` overlap) and encodes them using **`all-MiniLM-L6-v2`** (with sub-window mean pooling for chunks exceeding MiniLM's 256-token window).
4. **Persistent Vector Indexing**: Stores embeddings and rich role/visibility metadata in persistent **ChromaDB** (`backend/chroma_db/`).
5. **Permission-Filtered Retrieval & Grounded LLM Generation**: Filters vector search results by authenticated role, document ownership, and similarity threshold (`RETRIEVAL_MIN_SIMILARITY`), then prompts **Google Gemini** with strict grounding and prompt-injection defenses. If no relevant context exists, CampusSathi AI explicitly reports that the information was not found.

---

## Role-Based Access Control

| Role | Capabilities | Knowledge Access Scope |
| :--- | :--- | :--- |
| **Admin** | Upload/edit/delete/reprocess official & platform docs, manage user accounts, view Recharts analytics & activity logs, query AI. | All official (`official_public`, `admin_only`) and teacher documents. |
| **Teacher** | Upload/edit/delete/reprocess own teaching materials, configure visibility (`private`, `students_only`, `teachers_only`, `students_and_teachers`), query AI. | Official public docs, own uploads, and peer teacher docs explicitly shared with teachers. |
| **Student** | Ask natural-language questions via AI chat, inspect source citations & excerpts, search chat history, preview/download shared materials. | Official public docs and teacher resources explicitly shared with students. |

---

## Project Structure

```text
CampusSathi AI/
├── backend/
│   ├── app/
│   │   ├── api/            # auth, admin, teacher, student, documents, ai routers
│   │   ├── core/           # config, database, security (JWT/bcrypt), dependencies, rate limiter
│   │   ├── models/         # domain enums & visibility flag helpers
│   │   ├── schemas/        # Pydantic v2 schemas
│   │   ├── services/       # document_processor, text_chunker, embedding_service,
│   │   │                   # vector_store, ingestion_pipeline, retrieval_service,
│   │   │                   # llm_service, rag_service, document_service, activity_service
│   │   ├── utils/          # file validation & safe storage
│   │   └── main.py
│   ├── tests/              # pytest end-to-end integration & RAG test suite
│   ├── uploads/            # stored uploaded files
│   ├── chroma_db/          # persistent ChromaDB storage
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── components/     # ChatInterface, DocumentTable, Upload/Edit/Preview modals, StatusBadge
│   │   ├── context/        # AuthContext
│   │   ├── hooks/          # useDocumentPolling
│   │   ├── layouts/        # DashboardLayout
│   │   ├── pages/          # Login, Register, Admin, Teacher, Student dashboards
│   │   ├── services/       # Axios + SSE API client
│   │   └── utils/
│   ├── package.json
│   └── vite.config.js
├── CampusSathi_AI.postman_collection.json
└── README.md
```

---

## Prerequisites

- **Python 3.12**
- **Node.js 20+** and **npm**
- **MongoDB Community Server** (running on `mongodb://localhost:27017`)
- **Google Gemini API Key** (`GEMINI_API_KEY`)
- *(Optional)* **Tesseract OCR** installed on PATH for scanned image-only PDFs

---

## Setup & Running Locally

### 1. Backend Setup

```powershell
cd backend
cp .env.example .env
# Edit backend/.env and set GEMINI_API_KEY and a strong JWT_SECRET_KEY

.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\uvicorn.exe app.main:app --reload --host 127.0.0.1 --port 8000
```

- Default seeded Admin login (configurable in `backend/.env`):
  - **Email**: `admin@campussathi.edu`
  - **Password**: `Admin@12345`
- Interactive API docs: `http://127.0.0.1:8000/docs`

### 2. Frontend Setup

```powershell
cd frontend
npm install
npm run dev
```

- Open `http://localhost:5173` in your browser. Vite proxies `/api` requests automatically to `http://127.0.0.1:8000`.

### 3. Running Automated Tests

Ensure MongoDB is running on `localhost:27017`, then run:

```powershell
cd backend
.\.venv\Scripts\pytest.exe -v
```

---

## Key API Endpoints

- **Auth**: `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`
- **Admin**: `GET /api/admin/dashboard`, `POST /api/admin/documents/upload`, `GET /api/admin/documents`, `PUT /api/admin/documents/{id}`, `DELETE /api/admin/documents/{id}`, `GET /api/admin/users`, `POST /api/admin/users`, `PUT /api/admin/users/{id}/status`, `GET /api/admin/analytics`, `GET /api/admin/activity-logs`
- **Teacher**: `GET /api/teacher/dashboard`, `POST /api/teacher/documents/upload`, `GET /api/teacher/documents`, `PUT /api/teacher/documents/{id}`, `DELETE /api/teacher/documents/{id}`
- **Student**: `GET /api/student/dashboard`, `GET /api/student/documents`
- **Documents**: `GET /api/documents/{id}/status`, `POST /api/documents/{id}/reprocess`, `GET /api/documents/{id}/preview`, `GET /api/documents/{id}/download`
- **AI & Chat**: `POST /api/ai/chat`, `POST /api/ai/chat/stream`, `GET /api/ai/chat/sessions`, `GET /api/ai/chat/{session_id}`, `DELETE /api/ai/chat/{session_id}`

## Research Paper

**CampusSathi AI: A Role-Based Intelligent University Assistance System Using Generative AI, Large Language Models and Retrieval-Augmented Generation**

**Author:** B S Prashantha  
**USN:** SCA25MCA007  
**Institution:** Dayananda Sagar University, Bengaluru

The research paper presents the system architecture, automatic document indexing, semantic retrieval, permission-aware RAG methodology, implementation, evaluation methodology and future research directions.

[Read Research Paper (PDF)](docs/CampusSathi_AI_Research_Paper.pdf)
