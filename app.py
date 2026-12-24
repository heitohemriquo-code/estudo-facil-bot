import os
import sqlite3
import uuid
from pathlib import Path
from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request, session
from roblox_ai import answer_roblox_question

load_dotenv()
BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "data" / "roblox_ai.db"
DB_PATH.parent.mkdir(exist_ok=True)

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "change-this-secret-before-deploying")
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = os.getenv("COOKIE_SECURE", "false").lower() == "true"

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conversation_id TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
            content TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_messages_conversation ON messages(conversation_id, id)")

@app.get("/")
def index():
    if "conversation_id" not in session:
        session["conversation_id"] = str(uuid.uuid4())
    return render_template("index.html")

@app.get("/api/history")
def history():
    conversation_id = session.setdefault("conversation_id", str(uuid.uuid4()))
    with db() as conn:
        rows = conn.execute(
            "SELECT role, content FROM messages WHERE conversation_id = ? ORDER BY id DESC LIMIT 40",
            (conversation_id,),
        ).fetchall()
    return jsonify({"messages": [dict(row) for row in reversed(rows)]})

@app.post("/api/chat")
def chat():
    payload = request.get_json(silent=True) or {}
    message = str(payload.get("message", "")).strip()
    if not message:
        return jsonify({"error": "Digite uma mensagem."}), 400
    if len(message) > 8000:
        return jsonify({"error": "A mensagem é muito longa. Limite: 8.000 caracteres."}), 400
    conversation_id = session.setdefault("conversation_id", str(uuid.uuid4()))
    with db() as conn:
        previous = conn.execute(
            "SELECT role, content FROM messages WHERE conversation_id = ? ORDER BY id DESC LIMIT 12",
            (conversation_id,),
        ).fetchall()
        history_items = [dict(row) for row in reversed(previous)]
        conn.execute("INSERT INTO messages (conversation_id, role, content) VALUES (?, 'user', ?)", (conversation_id, message))
    try:
        response = answer_roblox_question(message, history_items)
    except EnvironmentError as exc:
        return jsonify({"error": str(exc)}), 503
    except Exception:
        app.logger.exception("Erro ao consultar o modelo")
        return jsonify({"error": "Não consegui consultar a IA agora. Confira a chave da API e tente novamente."}), 502
    with db() as conn:
        conn.execute("INSERT INTO messages (conversation_id, role, content) VALUES (?, 'assistant', ?)", (conversation_id, response))
    return jsonify({"reply": response})

@app.post("/api/new-chat")
def new_chat():
    session["conversation_id"] = str(uuid.uuid4())
    return jsonify({"ok": True})

@app.get("/health")
def health():
    return jsonify({"status": "ok", "app": "Roblox Studio AI"})

if __name__ == "__main__":
    init_db()
    app.run(host="127.0.0.1", port=int(os.getenv("PORT", "5000")), debug=False)
