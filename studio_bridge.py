import hmac
import json
import os
import sqlite3
import uuid
from pathlib import Path
from flask import request

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "data" / "roblox_ai.db"

ALLOWED_CLASSES = {
    "Folder", "Model", "Part", "WedgePart", "CornerWedgePart", "TrussPart",
    "SpawnLocation", "Script", "LocalScript", "ModuleScript", "ScreenGui",
    "Frame", "TextLabel", "TextButton", "TextBox", "ImageLabel", "ImageButton",
    "UICorner", "UIStroke", "UIListLayout", "UIGridLayout", "UIPadding",
    "UIAspectRatioConstraint", "PointLight", "SpotLight", "SurfaceLight",
    "Attachment", "Highlight"
}
ALLOWED_PROPERTIES = {
    "Name", "Anchored", "CanCollide", "CanTouch", "CanQuery", "Transparency",
    "Reflectance", "Material", "Color", "Size", "Position", "Orientation",
    "Shape", "TopSurface", "BottomSurface",
    "BackgroundColor3", "BackgroundTransparency", "BorderSizePixel",
    "Text", "TextColor3", "TextSize", "TextScaled", "TextWrapped",
    "Font", "TextXAlignment", "TextYAlignment", "Visible", "Active",
    "Selectable", "Size", "Position", "AnchorPoint", "LayoutOrder",
    "Rotation", "ZIndex", "AutomaticSize", "ClipsDescendants",
    "Thickness", "Enabled", "Brightness", "Range",
    "Angle", "Face", "LightColor"
}

def bridge_token():
    return os.getenv("STUDIO_BRIDGE_TOKEN", "").strip()

def authorized(req=request):
    expected = bridge_token()
    supplied = req.headers.get("X-Studio-Token", "")
    return bool(expected) and hmac.compare_digest(expected, supplied)

def validate_plan(plan):
    if not isinstance(plan, dict) or not isinstance(plan.get("operations"), list):
        raise ValueError("Plano de alterações inválido.")
    operations = plan["operations"]
    if not 1 <= len(operations) <= 100:
        raise ValueError("Um plano deve conter entre 1 e 100 operações.")
    clean = []
    for op in operations:
        if not isinstance(op, dict):
            raise ValueError("Operação inválida.")
        kind = op.get("op")
        path = op.get("path", "")
        if (not isinstance(path, str) or len(path) > 500 or path.startswith("/")
                or "\\" in path or ".." in path.split("/")
                or any(part == "" for part in path.split("/") if path)):
            raise ValueError("Caminho de objeto inválido.")
        if kind == "create":
            cls = op.get("class_name")
            name = op.get("name")
            if (cls not in ALLOWED_CLASSES or not isinstance(name, str) or not name
                    or len(name) > 100 or "/" in name or "\\" in name):
                raise ValueError("Classe ou nome não permitido para criação.")
            props = op.get("properties", {})
            if not isinstance(props, dict) or len(props) > 25 or any(k not in ALLOWED_PROPERTIES for k in props):
                raise ValueError("A criação contém propriedades não permitidas.")
            clean.append({"op": kind, "path": path, "class_name": cls, "name": name, "properties": props})
        elif kind == "set_property":
            prop = op.get("property")
            if prop not in ALLOWED_PROPERTIES or "value" not in op:
                raise ValueError("Propriedade não permitida.")
            clean.append({"op": kind, "path": path, "property": prop, "value": op["value"]})
        elif kind == "set_source":
            source = op.get("source")
            if not path or not isinstance(source, str) or len(source) > 20000:
                raise ValueError("Código ou caminho inválido.")
            clean.append({"op": kind, "path": path, "source": source})
        elif kind == "delete":
            if not path or path in {"Workspace", "game", "DataModel"}:
                raise ValueError("Não é permitido remover este objeto.")
            clean.append({"op": kind, "path": path})
        else:
            raise ValueError("Tipo de operação não permitido.")
    return {"summary": str(plan.get("summary", "Alterações solicitadas"))[:300], "operations": clean}

def save_snapshot(conn, snapshot):
    if not isinstance(snapshot, dict):
        raise ValueError("Snapshot inválido.")
    snapshot = {
        "place_name": str(snapshot.get("place_name", ""))[:120],
        "game_id": str(snapshot.get("game_id", ""))[:40],
        "captured_at": str(snapshot.get("captured_at", ""))[:40],
        "instances": snapshot.get("instances", [])[:1500] if isinstance(snapshot.get("instances", []), list) else [],
        "scripts": snapshot.get("scripts", [])[:30] if isinstance(snapshot.get("scripts", []), list) else [],
    }
    conn.execute(
        "INSERT INTO studio_state (id, snapshot, updated_at) VALUES (1, ?, CURRENT_TIMESTAMP) "
        "ON CONFLICT(id) DO UPDATE SET snapshot=excluded.snapshot, updated_at=CURRENT_TIMESTAMP",
        (json.dumps(snapshot, ensure_ascii=False),),
    )

def latest_snapshot(conn):
    row = conn.execute("SELECT snapshot FROM studio_state WHERE id=1").fetchone()
    return json.loads(row["snapshot"]) if row else None

def create_plan(conn, conversation_id, plan):
    plan = validate_plan(plan)
    plan_id = str(uuid.uuid4())
    conn.execute(
        "INSERT INTO studio_plans (id, conversation_id, plan_json, status) VALUES (?, ?, ?, 'pending')",
        (plan_id, conversation_id, json.dumps(plan, ensure_ascii=False)),
    )
    return plan_id, plan

def approve_plan(conn, plan_id, conversation_id):
    row = conn.execute(
        "SELECT plan_json, status FROM studio_plans WHERE id=? AND conversation_id=?",
        (plan_id, conversation_id),
    ).fetchone()
    if not row or row["status"] != "pending":
        return False
    conn.execute("UPDATE studio_plans SET status='approved' WHERE id=?", (plan_id,))
    conn.execute(
        "INSERT INTO studio_commands (id, plan_id, payload, status) VALUES (?, ?, ?, 'queued')",
        (str(uuid.uuid4()), plan_id, row["plan_json"]),
    )
    return True

def claim_command(conn):
    row = conn.execute(
        "SELECT id, payload FROM studio_commands WHERE status='queued' ORDER BY rowid LIMIT 1"
    ).fetchone()
    if not row:
        return None
    conn.execute("UPDATE studio_commands SET status='running' WHERE id=?", (row["id"],))
    return {"command_id": row["id"], "plan": json.loads(row["payload"])}

def finish_command(conn, command_id, result):
    conn.execute(
        "UPDATE studio_commands SET status='finished', result=? WHERE id=? AND status='running'",
        (json.dumps(result, ensure_ascii=False)[:12000], command_id),
    )
