import os
import sqlite3
import uuid
from pathlib import Path
from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request, session
from roblox_ai import answer_roblox_question, extract_studio_plan
from studio_bridge import (
    authorized, save_snapshot, latest_snapshot, create_plan,
    approve_plan, claim_command, finish_command
)

load_dotenv()
BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "data" / "roblox_ai.db"
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "change-this-secret-before-deploying")
app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024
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
        conn.execute("""CREATE TABLE IF NOT EXISTS studio_state (
            id INTEGER PRIMARY KEY CHECK(id=1), snapshot TEXT NOT NULL,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS studio_plans (
            id TEXT PRIMARY KEY, conversation_id TEXT NOT NULL,
            plan_json TEXT NOT NULL, status TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS studio_commands (
            id TEXT PRIMARY KEY, plan_id TEXT NOT NULL,
            payload TEXT NOT NULL, status TEXT NOT NULL,
            result TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""")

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
        snapshot = latest_snapshot(conn)
        conn.execute("INSERT INTO messages (conversation_id, role, content) VALUES (?, 'user', ?)", (conversation_id, message))
    try:
        raw_response = answer_roblox_question(message, history_items, snapshot)
        plan, response = extract_studio_plan(raw_response)
        plan_info = None
        if plan:
            with db() as conn:
                plan_id, validated_plan = create_plan(conn, conversation_id, plan)
            plan_info = {
                "id": plan_id,
                "summary": validated_plan["summary"],
                "operation_count": len(validated_plan["operations"]),
                "operations": validated_plan["operations"]
            }
            response += "\n\nPreparei um plano de alterações para o Roblox Studio. Revise e aprove antes de executar."
    except EnvironmentError as exc:
        return jsonify({"error": str(exc)}), 503
    except ValueError as exc:
        app.logger.warning("Plano do Studio rejeitado: %s", exc)
        response = "A IA propôs alterações, mas o servidor bloqueou o plano por segurança: " + str(exc)
        plan_info = None
    except Exception:
        app.logger.exception("Erro ao consultar o modelo")
        return jsonify({"error": "Não consegui consultar a IA agora. Confira a chave da API e tente novamente."}), 502
    with db() as conn:
        conn.execute("INSERT INTO messages (conversation_id, role, content) VALUES (?, 'assistant', ?)", (conversation_id, response))
    return jsonify({"reply": response, "studio_plan": plan_info})

@app.post("/api/new-chat")
def new_chat():
    session["conversation_id"] = str(uuid.uuid4())
    return jsonify({"ok": True})

@app.get("/api/studio/status")
def studio_status():
    if not authorized():
        return jsonify({"error": "Token inválido."}), 401
    return jsonify({"status": "authorized", "bridge": "Roblox Studio AI"})

@app.post("/api/studio/snapshot")
def studio_snapshot():
    if not authorized():
        return jsonify({"error": "Token inválido."}), 401
    snapshot = request.get_json(silent=True)
    try:
        with db() as conn:
            save_snapshot(conn, snapshot)
        return jsonify({"ok": True})
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

@app.get("/api/studio/commands/next")
def studio_next_command():
    if not authorized():
        return jsonify({"error": "Token inválido."}), 401
    with db() as conn:
        command = claim_command(conn)
    return jsonify({"command": command})

@app.post("/api/studio/commands/<command_id>/result")
def studio_command_result(command_id):
    if not authorized():
        return jsonify({"error": "Token inválido."}), 401
    result = request.get_json(silent=True) or {}
    with db() as conn:
        finish_command(conn, command_id, result)
    return jsonify({"ok": True})

@app.post("/api/studio/approve/<plan_id>")
def studio_approve(plan_id):
    conversation_id = session.get("conversation_id")
    if not conversation_id:
        return jsonify({"error": "Conversa não encontrada."}), 400
    with db() as conn:
        approved = approve_plan(conn, plan_id, conversation_id)
    if not approved:
        return jsonify({"error": "Plano não encontrado ou já processado."}), 404
    return jsonify({"ok": True, "message": "Plano aprovado. O plugin receberá as alterações."})

@app.get("/health")
def health():
    return jsonify({"status": "ok", "app": "Roblox Studio AI", "studio_bridge": bool(os.getenv("STUDIO_BRIDGE_TOKEN"))})

if __name__ == "__main__":
    init_db()
    app.run(host="127.0.0.1", port=int(os.getenv("PORT", "5000")), debug=False)
