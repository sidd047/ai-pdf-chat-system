import base64
import csv
import io
import os
import re
import time
import streamlit as st
from pypdf import PdfReader
from google import genai
from database import (
    init_db,
    save_document,
    get_document_chunks,
    get_document_bytes,
    get_chunks_by_filenames,
    get_pdfs_by_filenames,
    save_search,
    get_history,
    get_history_for_document,
    get_documents,
    clear_history,
)

# Page setup
st.set_page_config(page_title="AI PDF Chat System", page_icon="📄", layout="wide")
init_db()

# Custom CSS for a cleaner, modern UI
st.markdown(
    """
    <style>
    .block-container { padding-top: 2rem; padding-bottom: 2rem; max-width: 1120px; }
    .metric-card {
        background: linear-gradient(135deg, #f8fafc 0%, #eef2ff 100%);
        border: 1px solid #e2e8f0;
        border-radius: 14px;
        padding: 1rem 1.2rem;
    }
    .metric-label { font-size: 0.78rem; color: #64748b; font-weight: 600; text-transform: uppercase; letter-spacing: 0.04em; }
    .metric-value { font-size: 1.5rem; color: #1e293b; font-weight: 700; margin-top: 0.2rem; }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("📄 AI PDF Chat System")

if "active_tab" not in st.session_state:
    st.session_state["active_tab"] = "💬 PDF Chat"
if "chat_messages" not in st.session_state:
    st.session_state["chat_messages"] = []
if "pdf_files" not in st.session_state:
    st.session_state["pdf_files"] = {}


def get_saved_api_key() -> str:
    try:
        if "GEMINI_API_KEY" in st.secrets and st.secrets["GEMINI_API_KEY"]:
            return str(st.secrets["GEMINI_API_KEY"]).strip()
    except Exception:
        pass
    env_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if env_key:
        return env_key
    return ""


def save_local_api_key(key: str) -> None:
    os.makedirs(".streamlit", exist_ok=True)
    with open(os.path.join(".streamlit", "secrets.toml"), "w", encoding="utf-8") as f:
        f.write(f'GEMINI_API_KEY = "{key.strip()}"\n')


def load_saved_pdf_into_chat(
    doc_names_str: str,
    loaded_chunks: list,
    pdf_files_map: dict,
    file_count: int = 1,
    sig: str = "",
) -> None:
    st.session_state["chunks"] = loaded_chunks
    st.session_state["pdf_files"] = pdf_files_map
    st.session_state["doc_names"] = doc_names_str
    st.session_state["active_file_count"] = file_count
    st.session_state["last_uploaded_sig"] = sig
    past_qa = get_history_for_document(doc_names_str.split(",")[0].strip(), limit=30)
    restored_msgs = []
    for qa in past_qa:
        restored_msgs.append({"role": "user", "content": qa["question"]})
        restored_msgs.append(
            {"role": "assistant", "content": qa["answer"], "sources": qa.get("matched_pages", "")}
        )
    st.session_state["chat_messages"] = restored_msgs
    st.session_state["active_tab"] = "💬 PDF Chat"

def render_original_pdf(filename: str, raw_bytes: bytes) -> None:
    st.download_button(
        f"⬇️ Download {filename}",
        data=raw_bytes,
        file_name=filename,
        mime="application/pdf",
        key=f"dl_{filename}",
    )
    try:
        st.pdf(raw_bytes)
    except Exception:
        b64 = base64.b64encode(raw_bytes).decode("utf-8")
        st.markdown(
            f'<embed src="data:application/pdf;base64,{b64}" type="application/pdf" width="100%" height="620px" style="border:1px solid #e2e8f0; border-radius:10px;" />',
            unsafe_allow_html=True,
        )



# Sidebar: Setup & Clickable Recent PDFs
with st.sidebar:
    st.header("⚙️ Setup")
    stored_key = get_saved_api_key()

    if stored_key:
        st.success("✅ API Key loaded automatically")
        api_key = stored_key
        with st.expander("Change API Key"):
            custom_key = st.text_input("Use a different Gemini API Key", type="password")
            if custom_key.strip():
                api_key = custom_key.strip()
    else:
        api_key = st.text_input("Google Gemini API Key", type="password", help="Get a free API key from aistudio.google.com")
        if api_key.strip() and st.button("💾 Save Key for Next Time"):
            save_local_api_key(api_key.strip())
            st.success("Saved! You won't need to enter it again locally.")
            st.rerun()

    model_name = st.selectbox(
        "Gemini Model",
        ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-2.5-flash"],
        index=0,
    )
    st.divider()
    st.subheader("📚 Saved PDFs (Click to Open)")
    docs = get_documents(limit=15)
    if docs:
        for d in docs:
            label = f"📄 {d['filename']} ({d['total_pages']}p)"
            if st.button(label, key=f"open_doc_{d['id']}", use_container_width=True):
                loaded_chunks = get_document_chunks(d["id"])
                loaded_bytes = get_document_bytes(d["id"])
                if loaded_chunks:
                    files_map = {d["filename"]: loaded_bytes} if loaded_bytes else {}
                    load_saved_pdf_into_chat(d["filename"], loaded_chunks, files_map, 1, f"loaded_{d['id']}")
                    st.rerun()
                else:
                    st.warning("This older PDF was saved before full storage was enabled. Please re-upload it once.")
    else:
        st.info("No PDFs uploaded yet.")


def chunk_pages(reader: PdfReader, doc_name: str, chunk_size: int = 900, overlap: int = 150):
    chunks = []
    for page_idx, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        if not text:
            continue
        start = 0
        while start < len(text):
            end = start + chunk_size
            piece = text[start:end].strip()
            if len(piece) > 20:
                chunks.append({"doc": doc_name, "page": page_idx, "text": piece})
            if end >= len(text):
                break
            start += chunk_size - overlap
    return chunks


def retrieve_top_chunks(question: str, chunks, top_k: int = 6):
    selected = []
    seen_keys = set()
    page_matches = re.findall(r"page\s*(?:no\.?|number)?\s*(\d+)", question.lower())
    if page_matches:
        target_pages = {int(p) for p in page_matches}
        for c in chunks:
            key = (c["doc"], c["page"], c["text"])
            if c["page"] in target_pages and key not in seen_keys:
                selected.append(c)
                seen_keys.add(key)

    stop_words = {"the", "is", "are", "was", "were", "what", "how", "why", "when", "where", "who", "in", "of", "to", "a", "an", "for", "and", "or", "on", "with", "this", "that", "explain", "also", "page", "number", "no"}
    q_words = [w for w in re.findall(r"\w+", question.lower()) if len(w) > 1 and not w.isdigit() and w not in stop_words]
    scored = []
    for c in chunks:
        key = (c["doc"], c["page"], c["text"])
        if key in seen_keys:
            continue
        lower = (c["doc"] + " " + c["text"]).lower()
        score = sum(2 for w in q_words if w in lower)
        scored.append((score, c))
    scored.sort(key=lambda x: x[0], reverse=True)

    for score, c in scored:
        if len(selected) >= top_k:
            break
        if score > 0 or not selected:
            selected.append(c)
            seen_keys.add((c["doc"], c["page"], c["text"]))

    return selected[:top_k] if selected else chunks[:top_k]


# Top Stats Row
all_history = get_history(limit=500)
col_m1, col_m2, col_m3 = st.columns(3)
with col_m1:
    st.markdown(f'<div class="metric-card"><div class="metric-label">Uploaded PDFs</div><div class="metric-value">{len(docs)}</div></div>', unsafe_allow_html=True)
with col_m2:
    st.markdown(f'<div class="metric-card"><div class="metric-label">Saved Questions</div><div class="metric-value">{len(all_history)}</div></div>', unsafe_allow_html=True)
with col_m3:
    active_chunks = len(st.session_state.get("chunks", []))
    st.markdown(f'<div class="metric-card"><div class="metric-label">Active PDF Chunks</div><div class="metric-value">{active_chunks}</div></div>', unsafe_allow_html=True)

st.write("")
selected_tab = st.radio(
    "Navigation",
    ["💬 PDF Chat", "🕒 Search History"],
    horizontal=True,
    label_visibility="collapsed",
    key="active_tab",
)
st.divider()

if selected_tab == "💬 PDF Chat":
    uploaded_files = st.file_uploader("Upload one or more PDF files", type=["pdf"], accept_multiple_files=True)

    if uploaded_files:
        file_signature = tuple(sorted(f.name for f in uploaded_files))
        if st.session_state.get("last_uploaded_sig") != file_signature:
            all_chunks = []
            pdf_files_map = {}
            for f in uploaded_files:
                raw_bytes = f.getvalue()
                pdf_files_map[f.name] = raw_bytes
                reader = PdfReader(io.BytesIO(raw_bytes))
                file_chunks = chunk_pages(reader, f.name)
                all_chunks.extend(file_chunks)
                save_document(f.name, len(reader.pages), len(file_chunks), chunks=file_chunks, pdf_bytes=raw_bytes)

            st.session_state["chunks"] = all_chunks
            st.session_state["pdf_files"] = pdf_files_map
            st.session_state["doc_names"] = ", ".join(f.name for f in uploaded_files)
            st.session_state["active_file_count"] = len(uploaded_files)
            st.session_state["last_uploaded_sig"] = file_signature
            st.session_state["chat_messages"] = []
            st.rerun()

    chunks = st.session_state.get("chunks", [])
    pdf_files_map = st.session_state.get("pdf_files", {})
    doc_names = st.session_state.get("doc_names", "")
    file_count = st.session_state.get("active_file_count", 1)

    if chunks:
        st.success(f"Ready: **{file_count} PDF(s)** ({doc_names}) • {len(chunks)} searchable chunks")

        with st.expander("📖 View Original PDF"):
            if pdf_files_map:
                if len(pdf_files_map) > 1:
                    chosen_pdf = st.selectbox("Select PDF to view:", list(pdf_files_map.keys()))
                else:
                    chosen_pdf = next(iter(pdf_files_map.keys()))
                render_original_pdf(chosen_pdf, pdf_files_map[chosen_pdf])
            else:
                st.info("Original PDF file was not stored for this older upload. Re-upload it once to view it here as-is.")

        for msg in st.session_state["chat_messages"]:
            with st.chat_message(msg["role"]):
                st.write(msg["content"])
                if msg.get("sources"):
                    st.caption(f"Sources: {msg['sources']}")

        question = st.chat_input("Ask anything across your active PDFs...")
        if question and question.strip():
            if not api_key.strip():
                st.error("Please enter your Gemini API Key in the left sidebar.")
            else:
                st.session_state["chat_messages"].append({"role": "user", "content": question.strip()})
                with st.chat_message("user"):
                    st.write(question.strip())

                with st.chat_message("assistant"):
                    with st.spinner("Reading PDFs and generating answer..."):
                        top_chunks = retrieve_top_chunks(question, chunks, top_k=6)
                        sources_str = ", ".join(
                            sorted({f"{c['doc']} (p.{c['page']})" for c in top_chunks})
                        )
                        context = "\n\n".join(
                            f"[File: {c['doc']} | Page {c['page']}]: {c['text']}" for c in top_chunks
                        )

                        prompt = (
                            "You are a friendly, thorough AI tutor. Give a detailed, well-structured answer in English "
                            "using clear headings, bullet points, and examples. Base your explanation on the PDF context below "
                            "(citing file names and page numbers where relevant). If a small part of a multi-part question is missing "
                            "from the retrieved pages, briefly explain that concept clearly as well while noting what came directly from the PDFs.\n\n"
                            f"PDF Context:\n{context}\n\nQuestion: {question}"
                        )
                        try:
                            client = genai.Client(api_key=api_key.strip())
                            fallback_order = [model_name] + [
                                m for m in ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-2.5-flash"]
                                if m != model_name
                            ]
                            response = None
                            last_err = None
                            for m in fallback_order:
                                try:
                                    response = client.models.generate_content(model=m, contents=prompt)
                                    break
                                except Exception as err:
                                    last_err = err
                                    if "503" in str(err) or "429" in str(err) or "UNAVAILABLE" in str(err):
                                        time.sleep(1)
                                        continue
                                    raise err
                            if response is None:
                                raise last_err
                            answer = (response.text or "").strip()
                            save_search(doc_names, question.strip(), answer, sources_str)
                            st.write(answer)
                            st.caption(f"Sources: {sources_str} • Saved to search history")
                            st.session_state["chat_messages"].append(
                                {"role": "assistant", "content": answer, "sources": sources_str}
                            )
                        except Exception as exc:
                            st.error(f"API Error: {exc}")
    elif uploaded_files:
        st.warning("No readable text was found in the uploaded PDF(s) (they may be scanned image PDFs).")
    else:
        st.info("Upload a PDF above, or click any saved PDF in the left sidebar to open and chat with it.")

else:
    st.subheader("🔍 Saved Search History")
    col1, col2, col3 = st.columns([3, 1, 1])
    with col1:
        filter_q = st.text_input("Search history:", placeholder="Type a keyword or PDF name...")
    history_rows = get_history(search_query=filter_q, limit=100)

    with col2:
        if history_rows:
            csv_buf = io.StringIO()
            writer = csv.DictWriter(csv_buf, fieldnames=["id", "document_name", "question", "answer", "matched_pages", "created_at"])
            writer.writeheader()
            writer.writerows(history_rows)
            st.download_button(
                "⬇️ Export CSV",
                data=csv_buf.getvalue(),
                file_name="pdf_search_history.csv",
                mime="text/csv",
            )
    with col3:
        if st.button("🗑️ Clear All"):
            clear_history()
            st.rerun()

    if not history_rows:
        st.info("No search history found yet.")
    else:
        for row in history_rows:
            with st.expander(f"❓ {row['question']}  —  📄 {row['document_name']} ({row['created_at']})"):
                st.write(row["answer"])
                if row["matched_pages"]:
                    st.caption(f"Sources: {row['matched_pages']}")
                if st.button("📂 Open PDF & Continue Chat", key=f"hist_open_{row['id']}"):
                    loaded = get_chunks_by_filenames(row["document_name"])
                    if loaded:
                        files_map = get_pdfs_by_filenames(row["document_name"])
                        count = len([n for n in row["document_name"].split(",") if n.strip()])
                        load_saved_pdf_into_chat(row["document_name"], loaded, files_map, count, f"hist_{row['id']}")
                        st.rerun()
                    else:
                        st.warning("Saved text for this older PDF is not available. Please re-upload it once.")







