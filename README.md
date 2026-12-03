# AI PDF Chat System (Beginner Project + SQLite Search History)

Bilkul zero se apna AI PDF Chat app chalane ke liye sirf 4 steps follow karein:

## 1. Python Install Karein
- [python.org](https://www.python.org/downloads/) se Python download aur install karein.
- Install karte waqt **"Add Python to PATH"** checkbox zaroor tick karein.

## 2. Free Gemini API Key Lein
- [Google AI Studio](https://aistudio.google.com/apikey) par jaakar ek free API key banayein.

## 3. Libraries Install Karein
Is folder mein Terminal / Command Prompt kholein aur run karein:
```bash
pip install -r requirements.txt
```

## 4. App Chalayein
```bash
streamlit run app.py
```

## Database (Search History) Kaise Kaam Karta Hai?
- Jab aap pehli baar app chalayenge, `pdf_chat_history.db` naam ki ek SQLite file automatically ban jayegi.
- Har upload ki gayi PDF aur aapke saare **Sawaal + AI Jawaab** is file mein hamesha ke liye save rahenge.
- Aap **Search History** tab mein jaakar purane sawaal search kar sakte hain aur CSV file ke roop mein download bhi kar sakte hain.
