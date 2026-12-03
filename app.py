import csv
import io
import re
import streamlit as st
from pypdf import PdfReader
from google import genai
from database import init_db, save_document, save_search, get_history, get_documents, clear_history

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
    .history-card {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 12px;
        padding: 1rem 1.15rem;
        margin-bottom: 0.75rem;
    }
    .history-meta { font-size: 0.78rem; color: #6366f1; font-weight: 600; margin-bottom: 0.35rem; }
    .stTabs [data-baseweb="tab-list"] { gap: 8px; }
    .stTabs [data-baseweb="tab"] {
        border-radius: 10px;
        padding: 8px 18px;
        font-weight: 600;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("📄 AI PDF Chat System")

# Sidebar: Setup & Recent PDFs
with st.sidebar:
    st.header("⚙️ Setup")
    api_key = st.text_input("Google Gemini API Key", type="password", help="Get a free API key from aistudio.google.com")
    model_name = st.selectbox(
        "Gemini Model",
        ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-2.5-flash"],
        index=0,
    )
    st.divider()
    st.subheader("📚 Uploaded PDFs")
    docs = get_documents(limit=10)
    if docs:
        for d in docs:
            st.markdown(f"- **{d['filename']}** ({d['total_pages']} pages)  \n  `{d['uploaded_at']}`")
    else:
        st.info("No PDFs uploaded yet.")


def chunk_pages(reader: PdfReader, chunk_size: int = 900, overlap: int = 150):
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
                chunks.append({"page": page_idx, "text": piece})
            if end >= len(text):
                break
            start += chunk_size - overlap
    return chunks


def retrieve_top_chunks(question: str, chunks, top_k: int = 6):
    # 1. Include any explicitly requested page numbers (e.g. "page 16", "page number 16")
    selected = []
    seen_texts = set()
    page_matches = re.findall(r"page\s*(?:no\.?|number)?\s*(\d+)", question.lower())
    if page_matches:
        target_pages = {int(p) for p in page_matches}
        for c in chunks:
            if c["page"] in target_pages and c["text"] not in seen_texts:
                selected.append(c)
                seen_texts.add(c["text"])

    # 2. Also search by keywords across the rest of the PDF so multi-part questions get full context
    stop_words = {"the", "is", "are", "was", "were", "what", "how", "why", "when", "where", "who", "in", "of", "to", "a", "an", "for", "and", "or", "on", "with", "this", "that", "explain", "also", "page", "number", "no"}
    q_words = [w for w in re.findall(r"\w+", question.lower()) if len(w) > 1 and not w.isdigit() and w not in stop_words]
    scored = []
    for c in chunks:
        if c["text"] in seen_texts:
            continue
        lower = c["text"].lower()
        score = sum(2 for w in q_words if w in lower)
        scored.append((score, c))
    scored.sort(key=lambda x: x[0], reverse=True)

    for score, c in scored:
        if len(selected) >= top_k:
            break
        if score > 0 or not selected:
            selected.append(c)
            seen_texts.add(c["text"])

    return selected[:top_k] if selected else chunks[:top_k]


if "chat_messages" not in st.session_state:
    st.session_state["chat_messages"] = []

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
tab_chat, tab_history = st.tabs(["💬 PDF Chat", "🕒 Search History"])

with tab_chat:
    uploaded_file = st.file_uploader("Upload your PDF file", type=["pdf"])

    if uploaded_file is not None:
        if st.session_state.get("last_uploaded_name") != uploaded_file.name:
            reader = PdfReader(uploaded_file)
            chunks = chunk_pages(reader)
            st.session_state["chunks"] = chunks
            st.session_state["doc_name"] = uploaded_file.name
            st.session_state["last_uploaded_name"] = uploaded_file.name
            st.session_state["chat_messages"] = []
            save_document(uploaded_file.name, len(reader.pages), len(chunks))
            st.rerun()

        chunks = st.session_state.get("chunks", [])
        if not chunks:
            st.warning("No readable text was found in this PDF (it may be a scanned image PDF).")
        else:
            st.success(f"Ready: **{uploaded_file.name}** ({len(chunks)} searchable chunks)")

            # Render conversation history in chat bubbles
            for msg in st.session_state["chat_messages"]:
                with st.chat_message(msg["role"]):
                    st.write(msg["content"])
                    if msg.get("pages"):
                        st.caption(f"Matched Pages: {msg['pages']}")

            question = st.chat_input("Ask anything about your PDF...")
            if question and question.strip():
                if not api_key.strip():
                    st.error("Please enter your Gemini API Key in the left sidebar.")
                else:
                    st.session_state["chat_messages"].append({"role": "user", "content": question.strip()})
                    with st.chat_message("user"):
                        st.write(question.strip())

                    with st.chat_message("assistant"):
                        with st.spinner("Reading PDF and generating answer..."):
                            top_chunks = retrieve_top_chunks(question, chunks, top_k=6)
                            pages_str = ", ".join(sorted({str(c["page"]) for c in top_chunks}, key=int))
                            context = "\n\n".join(f"[Page {c['page']}]: {c['text']}" for c in top_chunks)

                            prompt = (
                                "You are a friendly, thorough AI tutor. Give a detailed, well-structured answer in English "
                                "using clear headings, bullet points, and examples. Base your explanation on the PDF context below "
                                "(citing page numbers where relevant). If a small part of a multi-part question is missing from the "
                                "retrieved pages, briefly explain that concept clearly as well while noting what came directly from the PDF.\n\n"
                                f"PDF Context:\n{context}\n\nQuestion: {question}"
                            )
                            try:
                                client = genai.Client(api_key=api_key.strip())
                                response = client.models.generate_content(
                                    model=model_name,
                                    contents=prompt,
                                )
                                answer = (response.text or "").strip()
                                save_search(uploaded_file.name, question.strip(), answer, pages_str)
                                st.write(answer)
                                st.caption(f"Matched Pages: {pages_str} • Saved to search history")
                                st.session_state["chat_messages"].append(
                                    {"role": "assistant", "content": answer, "pages": pages_str}
                                )
                            except Exception as exc:
                                st.error(f"API Error: {exc}")

with tab_history:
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
                    st.caption(f"Matched PDF Pages: {row['matched_pages']}")
