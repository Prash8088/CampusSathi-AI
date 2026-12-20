"""End-to-end backend tests: auth, RBAC, ingestion, RAG retrieval, citations, sync, and persistence."""

import io
import shutil
from unittest.mock import patch

import pymupdf as fitz
from docx import Document as DocxDocument
from PIL import Image
from pptx import Presentation

from app.core.rate_limiter import SlidingWindowRateLimiter
from app.services.vector_store import vector_store


def _make_pdf_bytes(pages_text: list[str]) -> bytes:
    """Create a valid multi-page PDF in memory using PyMuPDF."""
    doc = fitz.open()
    for text in pages_text:
        page = doc.new_page()
        page.insert_text((72, 72), text, fontsize=11)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def _make_docx_bytes(paragraphs: list[str]) -> bytes:
    doc = DocxDocument()
    for p in paragraphs:
        doc.add_paragraph(p)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _login(client, email: str, password: str) -> dict:
    resp = client.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()


def _register(client, name: str, email: str, password: str, role: str) -> dict:
    resp = client.post(
        "/api/auth/register",
        json={
            "name": name,
            "email": email,
            "password": password,
            "role": role,
            "department": "Computer Applications",
            "semester": "1",
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def _auth_header(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_authentication_and_role_boundaries(client):
    # 1. Seeded admin login
    admin_data = _login(client, "admin@campussathi.edu", "Admin@12345")
    assert admin_data["user"]["role"] == "admin"

    # 2. Cannot self-register as admin
    bad_reg = client.post(
        "/api/auth/register",
        json={
            "name": "Fake Admin",
            "email": "fakeadmin@campussathi.edu",
            "password": "Password123!",
            "role": "admin",
        },
    )
    assert bad_reg.status_code == 422

    # 3. Register student and teacher
    student_data = _register(client, "Aarav Student", "aarav@campussathi.edu", "Student@123", "student")
    teacher_data = _register(client, "Prof. Meera", "meera@campussathi.edu", "Teacher@123", "teacher")

    # 4. Cross-role access checks
    assert client.get("/api/admin/dashboard", headers=_auth_header(student_data["access_token"])).status_code == 403
    assert client.get("/api/admin/dashboard", headers=_auth_header(teacher_data["access_token"])).status_code == 403
    assert client.get("/api/teacher/dashboard", headers=_auth_header(student_data["access_token"])).status_code == 403
    assert client.get("/api/student/dashboard", headers=_auth_header(teacher_data["access_token"])).status_code == 403

    # 5. Admin deactivates student -> login blocked
    student_id = student_data["user"]["id"]
    deact = client.put(
        f"/api/admin/users/{student_id}/status",
        json={"is_active": False},
        headers=_auth_header(admin_data["access_token"]),
    )
    assert deact.status_code == 200
    assert deact.json()["is_active"] is False

    blocked_login = client.post(
        "/api/auth/login",
        json={"email": "aarav@campussathi.edu", "password": "Student@123"},
    )
    assert blocked_login.status_code == 403


def test_document_upload_rag_citations_and_missing_info_refusal(client):
    admin_token = _login(client, "admin@campussathi.edu", "Admin@12345")["access_token"]
    student_token = _register(client, "Riya Student", "riya@campussathi.edu", "Student@123", "student")["access_token"]

    pdf_bytes = _make_pdf_bytes(
        [
            "Academic Regulations 2026\nSection 1: Attendance Policy\n"
            "Every student enrolled in the MCA and BTech programs must maintain a minimum attendance "
            "of 75 percent in each course during the semester to be eligible for end-semester examinations. "
            "Students with medical emergencies may apply for condonation down to 65 percent with Dean approval.",
            "Section 2: Scholarship Rules\n"
            "Merit-cum-means scholarships require a minimum CGPA of 8.50, verified income certificate, "
            "bonafide student ID card, and previous semester grade sheet submitted before October 15.",
        ]
    )

    upload_resp = client.post(
        "/api/admin/documents/upload",
        headers=_auth_header(admin_token),
        data={
            "title": "University Academic Regulations 2026",
            "document_type": "regulation",
            "visibility": "official_public",
            "academic_year": "2025-26",
        },
        files={"file": ("academic_regulations.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_resp.status_code == 201, upload_resp.text
    doc = upload_resp.json()
    doc_id = doc["id"]

    # FastAPI TestClient executes BackgroundTasks synchronously before returning
    status_resp = client.get(f"/api/documents/{doc_id}/status", headers=_auth_header(admin_token))
    assert status_resp.status_code == 200
    status_data = status_resp.json()
    assert status_data["processing_status"] == "Indexed successfully"
    assert status_data["page_count"] == 2
    assert status_data["chunk_count"] >= 1

    # Duplicate upload should be rejected with 409
    dup_resp = client.post(
        "/api/admin/documents/upload",
        headers=_auth_header(admin_token),
        data={
            "title": "Duplicate Regulations",
            "document_type": "regulation",
            "visibility": "official_public",
        },
        files={"file": ("academic_regulations.pdf", pdf_bytes, "application/pdf")},
    )
    assert dup_resp.status_code == 409

    # Ask an answerable question as Student; verify real retrieval + citation + grounded LLM call
    with patch("app.services.rag_service.llm_service.generate_answer") as mock_llm:
        mock_llm.return_value = (
            "According to University Academic Regulations 2026 (Page 1), the minimum attendance "
            "requirement is 75 percent in each course."
        )
        chat_resp = client.post(
            "/api/ai/chat",
            headers=_auth_header(student_token),
            json={"question": "What is the minimum attendance requirement to appear in end-semester examinations?"},
        )
        assert chat_resp.status_code == 200, chat_resp.text
        chat_data = chat_resp.json()
        assert chat_data["found_relevant_context"] is True
        assert len(chat_data["sources"]) >= 1
        assert chat_data["sources"][0]["document_name"] == "University Academic Regulations 2026"
        assert chat_data["sources"][0]["page_number"] == 1
        assert mock_llm.called
        passed_context = "\n".join(mock_llm.call_args.kwargs["context_blocks"])
        assert "75 percent" in passed_context

    # Ask a question completely absent from uploaded PDFs -> must NOT invent or call LLM
    with patch("app.services.rag_service.llm_service.generate_answer") as mock_llm_absent:
        absent_resp = client.post(
            "/api/ai/chat",
            headers=_auth_header(student_token),
            json={
                "question": "What is the underwater scuba diving club registration fee in Antarctica?",
                "session_id": chat_data["session_id"],
            },
        )
        assert absent_resp.status_code == 200
        absent_data = absent_resp.json()
        assert absent_data["found_relevant_context"] is False
        assert absent_data["sources"] == []
        assert "not find" in absent_data["answer"].lower()
        assert not mock_llm_absent.called

    # Verify chat history persistence
    sessions_resp = client.get("/api/ai/chat/sessions", headers=_auth_header(student_token))
    assert sessions_resp.status_code == 200
    assert len(sessions_resp.json()) == 1
    assert sessions_resp.json()[0]["message_count"] == 2


def test_teacher_and_student_permission_isolation(client):
    admin_token = _login(client, "admin@campussathi.edu", "Admin@12345")["access_token"]
    t1_token = _register(client, "Teacher One", "t1@campussathi.edu", "Teacher@123", "teacher")["access_token"]
    t2_token = _register(client, "Teacher Two", "t2@campussathi.edu", "Teacher@123", "teacher")["access_token"]
    student_token = _register(client, "Student One", "s1@campussathi.edu", "Student@123", "student")["access_token"]

    # Teacher 1 uploads private notes containing a unique topic
    notes_docx = _make_docx_bytes(
        [
            "Unit 3: Red-Black Trees and AVL Rotations\n"
            "Every Red-Black Tree satisfies five invariant properties including black root and "
            "equal black height along every simple path from a node to descendant leaves. "
            "Course code CS8421 secret midterm benchmark is 94 percent."
        ]
    )

    t1_upload = client.post(
        "/api/teacher/documents/upload",
        headers=_auth_header(t1_token),
        data={
            "title": "Data Structures Unit 3 Notes",
            "document_type": "subject_notes",
            "visibility": "private",
            "subject": "Data Structures",
            "semester": "1",
        },
        files={
            "file": (
                "ds_unit3.docx",
                notes_docx,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert t1_upload.status_code == 201, t1_upload.text
    t1_doc_id = t1_upload.json()["id"]

    # Student and Teacher 2 must NOT be able to preview or retrieve Teacher 1's private doc
    assert client.get(f"/api/documents/{t1_doc_id}/preview", headers=_auth_header(student_token)).status_code == 403
    assert client.get(f"/api/documents/{t1_doc_id}/preview", headers=_auth_header(t2_token)).status_code == 403
    assert client.delete(f"/api/teacher/documents/{t1_doc_id}", headers=_auth_header(t2_token)).status_code == 403

    with patch("app.services.rag_service.llm_service.generate_answer", return_value="Red-Black trees answer"):
        s_query = client.post(
            "/api/ai/chat",
            headers=_auth_header(student_token),
            json={"question": "Explain Red-Black Trees and AVL Rotations from Unit 3 CS8421"},
        ).json()
        assert s_query["found_relevant_context"] is False

        t2_query = client.post(
            "/api/ai/chat",
            headers=_auth_header(t2_token),
            json={"question": "Explain Red-Black Trees and AVL Rotations from Unit 3 CS8421"},
        ).json()
        assert t2_query["found_relevant_context"] is False

        # Teacher 1 CAN query their own private notes
        t1_query = client.post(
            "/api/ai/chat",
            headers=_auth_header(t1_token),
            json={"question": "Explain Red-Black Trees and AVL Rotations from Unit 3 CS8421"},
        ).json()
        assert t1_query["found_relevant_context"] is True
        assert t1_query["sources"][0]["document_id"] == t1_doc_id

    # Teacher 1 shares document with students ONLY (not other teachers)
    upd = client.put(
        f"/api/teacher/documents/{t1_doc_id}",
        headers=_auth_header(t1_token),
        json={"visibility": "students_only"},
    )
    assert upd.status_code == 200

    with patch("app.services.rag_service.llm_service.generate_answer", return_value="Red-Black trees answer"):
        s_query_after = client.post(
            "/api/ai/chat",
            headers=_auth_header(student_token),
            json={"question": "Explain Red-Black Trees and AVL Rotations from Unit 3 CS8421"},
        ).json()
        assert s_query_after["found_relevant_context"] is True

        # Teacher 2 still cannot retrieve a students_only document
        t2_query_after = client.post(
            "/api/ai/chat",
            headers=_auth_header(t2_token),
            json={"question": "Explain Red-Black Trees and AVL Rotations from Unit 3 CS8421"},
        ).json()
        assert t2_query_after["found_relevant_context"] is False

    # Admin uploads admin_only document -> Student & Teacher cannot access
    admin_only_txt = b"Internal Audit Budget: Campus cafeteria vendor contract renewal is 420000 USD."
    admin_upload = client.post(
        "/api/admin/documents/upload",
        headers=_auth_header(admin_token),
        data={
            "title": "Internal Audit Budget",
            "document_type": "other",
            "visibility": "admin_only",
        },
        files={"file": ("audit.txt", admin_only_txt, "text/plain")},
    )
    assert admin_upload.status_code == 201
    admin_doc_id = admin_upload.json()["id"]
    assert client.get(f"/api/documents/{admin_doc_id}/preview", headers=_auth_header(student_token)).status_code == 403
    assert client.put(
        f"/api/teacher/documents/{admin_doc_id}",
        headers=_auth_header(t1_token),
        json={"title": "Hacked"},
    ).status_code == 403


def test_document_update_delete_synchronization_and_persistence(client):
    admin_token = _login(client, "admin@campussathi.edu", "Admin@12345")["access_token"]
    student_token = _register(client, "Persist Student", "persist@campussathi.edu", "Student@123", "student")["access_token"]

    v1_txt = (
        b"Exam Guidelines 2026\n"
        b"The supplemental examination registration fee is 1500 rupees and the deadline is November 10."
    )
    up_resp = client.post(
        "/api/admin/documents/upload",
        headers=_auth_header(admin_token),
        data={
            "title": "Exam Guidelines",
            "document_type": "exam_notification",
            "visibility": "official_public",
        },
        files={"file": ("exam_v1.txt", v1_txt, "text/plain")},
    )
    assert up_resp.status_code == 201
    doc_id = up_resp.json()["id"]

    # Simulate backend restart by resetting ChromaDB client connection
    vector_store.reset_connection()
    assert vector_store.count_chunks(doc_id) >= 1

    # Update document with new file content -> old fee must vanish, new fee must appear
    v2_txt = (
        b"Revised Exam Guidelines 2026\n"
        b"The supplemental examination registration fee has been revised to 2200 rupees and the deadline is December 5."
    )
    upd_resp = client.put(
        f"/api/admin/documents/{doc_id}",
        headers=_auth_header(admin_token),
        data={"title": "Revised Exam Guidelines 2026"},
        files={"file": ("exam_v2.txt", v2_txt, "text/plain")},
    )
    assert upd_resp.status_code == 200

    with patch("app.services.rag_service.llm_service.generate_answer") as mock_llm:
        mock_llm.return_value = "Revised fee is 2200 rupees."
        chat_resp = client.post(
            "/api/ai/chat",
            headers=_auth_header(student_token),
            json={"question": "What is the supplemental examination registration fee and deadline?"},
        ).json()
        assert chat_resp["found_relevant_context"] is True
        passed_ctx = "\n".join(mock_llm.call_args.kwargs["context_blocks"])
        assert "2200 rupees" in passed_ctx
        assert "1500 rupees" not in passed_ctx

    # Delete document -> chunks purged and no longer retrievable
    del_resp = client.delete(f"/api/admin/documents/{doc_id}", headers=_auth_header(admin_token))
    assert del_resp.status_code == 204
    assert vector_store.count_chunks(doc_id) == 0

    after_del = client.post(
        "/api/ai/chat",
        headers=_auth_header(student_token),
        json={"question": "What is the supplemental examination registration fee and deadline?"},
    ).json()
    assert after_del["found_relevant_context"] is False


def test_corrupted_pdf_and_invalid_upload_error_handling(client):
    admin_token = _login(client, "admin@campussathi.edu", "Admin@12345")["access_token"]

    # Unsupported extension
    bad_ext = client.post(
        "/api/admin/documents/upload",
        headers=_auth_header(admin_token),
        data={"title": "Bad Script", "document_type": "other", "visibility": "official_public"},
        files={"file": ("malware.exe", b"MZ12345", "application/octet-stream")},
    )
    assert bad_ext.status_code == 400

    # Spoofed PDF header
    fake_pdf = client.post(
        "/api/admin/documents/upload",
        headers=_auth_header(admin_token),
        data={"title": "Fake PDF", "document_type": "other", "visibility": "official_public"},
        files={"file": ("fake.pdf", b"NOT A PDF", "application/pdf")},
    )
    assert fake_pdf.status_code == 400

    # Corrupted PDF with %PDF- header -> uploaded then marked Failed gracefully
    corrupt_pdf = client.post(
        "/api/admin/documents/upload",
        headers=_auth_header(admin_token),
        data={"title": "Corrupt PDF", "document_type": "other", "visibility": "official_public"},
        files={"file": ("corrupt.pdf", b"%PDF-1.4 corrupted-stream-garbage", "application/pdf")},
    )
    assert corrupt_pdf.status_code == 201
    doc_id = corrupt_pdf.json()["id"]
    status_resp = client.get(f"/api/documents/{doc_id}/status", headers=_auth_header(admin_token)).json()
    assert status_resp["processing_status"] == "Failed"
    assert status_resp["error_message"]


def test_pptx_dashboards_analytics_and_chat_management(client):
    admin_token = _login(client, "admin@campussathi.edu", "Admin@12345")["access_token"]
    teacher_token = _register(client, "Prof. Rao", "rao@campussathi.edu", "Teacher@123", "teacher")["access_token"]
    student_token = _register(client, "Kavya Student", "kavya@campussathi.edu", "Student@123", "student")["access_token"]

    # Create a real PPTX deck in memory
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    slide.shapes.title.text = "Database Normalization"
    slide.placeholders[1].text = (
        "Third Normal Form (3NF) eliminates transitive functional dependencies "
        "between non-key attributes and candidate keys."
    )
    pptx_buf = io.BytesIO()
    prs.save(pptx_buf)

    up_pptx = client.post(
        "/api/teacher/documents/upload",
        headers=_auth_header(teacher_token),
        data={
            "title": "DBMS Normalization Slides",
            "document_type": "study_material",
            "visibility": "students_and_teachers",
            "subject": "Database Management Systems",
            "semester": "2",
        },
        files={
            "file": (
                "dbms_3nf.pptx",
                pptx_buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            )
        },
    )
    assert up_pptx.status_code == 201, up_pptx.text
    pptx_id = up_pptx.json()["id"]

    # Verify preview and download work for authorized student
    preview = client.get(f"/api/documents/{pptx_id}/preview", headers=_auth_header(student_token))
    assert preview.status_code == 200
    assert "Third Normal Form" in preview.json()["pages"][0]["text"]

    download = client.get(f"/api/documents/{pptx_id}/download", headers=_auth_header(student_token))
    assert download.status_code == 200

    # Verify Student, Teacher, and Admin dashboards + Analytics + Activity Logs
    s_dash = client.get("/api/student/dashboard", headers=_auth_header(student_token))
    assert s_dash.status_code == 200
    assert s_dash.json()["accessible_teacher_documents"] == 1

    t_dash = client.get("/api/teacher/dashboard", headers=_auth_header(teacher_token))
    assert t_dash.status_code == 200
    assert t_dash.json()["indexed_my_documents"] == 1

    a_dash = client.get("/api/admin/dashboard", headers=_auth_header(admin_token))
    assert a_dash.status_code == 200
    assert a_dash.json()["total_documents"] == 1
    assert a_dash.json()["total_users"] == 3

    analytics = client.get("/api/admin/analytics", headers=_auth_header(admin_token))
    assert analytics.status_code == 200
    assert len(analytics.json()["daily_activity"]) == 7

    logs = client.get("/api/admin/activity-logs", headers=_auth_header(admin_token))
    assert logs.status_code == 200
    assert len(logs.json()) >= 1

    # Verify reprocess endpoint and chat session search + deletion
    reproc = client.post(f"/api/documents/{pptx_id}/reprocess", headers=_auth_header(teacher_token))
    assert reproc.status_code == 200

    with patch("app.services.rag_service.llm_service.generate_answer", return_value="3NF removes transitive dependencies."):
        chat = client.post(
            "/api/ai/chat",
            headers=_auth_header(student_token),
            json={"question": "What does Third Normal Form (3NF) eliminate in DBMS?"},
        )
        assert chat.status_code == 200
        sess_id = chat.json()["session_id"]

    search_sess = client.get("/api/ai/chat/sessions?search=transitive", headers=_auth_header(student_token))
    assert search_sess.status_code == 200
    assert len(search_sess.json()) == 1

    del_sess = client.delete(f"/api/ai/chat/{sess_id}", headers=_auth_header(student_token))
    assert del_sess.status_code == 204
    assert client.get(f"/api/ai/chat/{sess_id}", headers=_auth_header(student_token)).status_code == 404


def test_scanned_pdf_header_footer_stripping_visibility_sync_and_rate_limit(client):
    admin_token = _login(client, "admin@campussathi.edu", "Admin@12345")["access_token"]
    student_token = _register(client, "Megha Student", "megha@campussathi.edu", "Student@123", "student")["access_token"]

    # 1. Multi-page PDF with repeated header/footer + admin_only visibility initially
    repeated_header = "CampusSathi University Official Gazette"
    repeated_footer = "Confidential Draft - Internal Use"
    pages = [
        f"{repeated_header}\nPage 1 Body: The library operates from 8 AM to 10 PM on weekdays.\n{repeated_footer}",
        f"{repeated_header}\nPage 2 Body: Hostel curfew begins at 10:30 PM for all residents.\n{repeated_footer}",
        f"{repeated_header}\nPage 3 Body: Examination hall entry closes 15 minutes after start.\n{repeated_footer}",
        f"{repeated_header}\nPage 4 Body: Convocation registration opens on January 20.\n{repeated_footer}",
    ]
    pdf_bytes = _make_pdf_bytes(pages)

    up_resp = client.post(
        "/api/admin/documents/upload",
        headers=_auth_header(admin_token),
        data={
            "title": "Campus Operations Manual",
            "document_type": "notice",
            "visibility": "admin_only",
        },
        files={"file": ("manual.pdf", pdf_bytes, "application/pdf")},
    )
    assert up_resp.status_code == 201
    doc_id = up_resp.json()["id"]

    # Repeated header/footer should have been stripped from preview text
    preview = client.get(f"/api/documents/{doc_id}/preview", headers=_auth_header(admin_token)).json()
    assert repeated_header not in preview["pages"][0]["text"]
    assert "library operates from 8 AM to 10 PM" in preview["pages"][0]["text"]

    # Student cannot retrieve while admin_only
    with patch("app.services.rag_service.llm_service.generate_answer", return_value="8 AM to 10 PM"):
        blocked = client.post(
            "/api/ai/chat",
            headers=_auth_header(student_token),
            json={"question": "What are the library operating hours on weekdays?"},
        ).json()
        assert blocked["found_relevant_context"] is False

        # Admin switches metadata visibility -> official_public (ChromaDB metadata syncs in-place)
        upd = client.put(
            f"/api/admin/documents/{doc_id}",
            headers=_auth_header(admin_token),
            json={"visibility": "official_public"},
        )
        assert upd.status_code == 200

        allowed = client.post(
            "/api/ai/chat",
            headers=_auth_header(student_token),
            json={"question": "What are the library operating hours on weekdays?"},
        ).json()
        assert allowed["found_relevant_context"] is True
        assert allowed["sources"][0]["document_id"] == doc_id

    # 2. Image-only scanned PDF handling
    img_buf = io.BytesIO()
    Image.new("RGB", (400, 200), color="white").save(img_buf, format="PNG")
    scanned_doc = fitz.open()
    scanned_page = scanned_doc.new_page()
    scanned_page.insert_image(fitz.Rect(20, 20, 380, 180), stream=img_buf.getvalue())
    scanned_bytes = scanned_doc.tobytes()
    scanned_doc.close()

    scan_resp = client.post(
        "/api/admin/documents/upload",
        headers=_auth_header(admin_token),
        data={"title": "Scanned Circular", "document_type": "notice", "visibility": "official_public"},
        files={"file": ("scanned.pdf", scanned_bytes, "application/pdf")},
    )
    assert scan_resp.status_code == 201
    scan_status = client.get(
        f"/api/documents/{scan_resp.json()['id']}/status",
        headers=_auth_header(admin_token),
    ).json()
    if shutil.which("tesseract") is None:
        assert scan_status["processing_status"] == "Failed"
        assert scan_status["extracted_text_status"] == "OCR_REQUIRED"
    else:
        assert scan_status["extracted_text_status"] in {"OCR_EXTRACTED", "EMPTY"}

    # 3. Sliding-window AI rate limiter enforces 429
    strict_limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=60)
    with patch("app.api.ai.get_ai_rate_limiter", return_value=strict_limiter):
        r1 = client.post("/api/ai/chat", headers=_auth_header(student_token), json={"question": "Test 1"})
        r2 = client.post("/api/ai/chat", headers=_auth_header(student_token), json={"question": "Test 2"})
        r3 = client.post("/api/ai/chat", headers=_auth_header(student_token), json={"question": "Test 3"})
        assert r1.status_code == 200
        assert r2.status_code == 200
        assert r3.status_code == 429


