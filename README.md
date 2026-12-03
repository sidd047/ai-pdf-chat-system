# 📄 AI PDF Chat System

🔗 **Live Demo:** [Click here to open AI PDF Chat System](https://sidd-ai-pdf-chat.streamlit.app/)

An interactive **AI PDF Chat System** built with **Python**, **Streamlit**, **Google Gemini API**, and **SQLite**. Upload any text-based PDF, ask questions in natural language, and automatically store uploaded document metadata and Q&A search history in a local SQLite database.

---

## ✨ Features

- **PDF Text Extraction & Chunking:** Extracts text page-by-page using `pypdf` and splits it into overlapping chunks for accurate context retrieval.
- **AI-Powered Q&A (RAG):** Retrieves the most relevant PDF chunks for each question and generates grounded answers using Google Gemini (`gemini-3.5-flash-lite`, `gemini-3.8-flash`, or `gemini-2.5-flash`).
- **Persistent Search History (SQLite):** Saves uploaded PDFs (`documents` table) and every question, answer, matched page numbers, and timestamp (`search_history` table) in `pdf_chat_history.db`.
- **Search & Export:** Filter saved Q&A history by keyword or PDF filename, and export your history as a **CSV** file.
- **Modern Chat Interface:** Clean Streamlit UI with live stats cards, chat bubbles, and sidebar document tracking.

---

## 🛠️ Tech Stack

- **Frontend / UI:** [Streamlit](https://streamlit.io/)
- **LLM / AI:** [Google GenAI SDK (`google-genai`)](https://pypi.org/project/google-genai/)
- **PDF Parsing:** [pypdf](https://pypi.org/project/pypdf/)
- **Database:** SQLite (`sqlite3` — built into Python)

---

## 📁 Project Structure

```text
ai-pdf-chat-system/
├── app.py               # Main Streamlit web application
├── database.py          # SQLite database initialization, queries, and history helpers
├── requirements.txt     # Python dependencies
└── README.md            # Project documentation
