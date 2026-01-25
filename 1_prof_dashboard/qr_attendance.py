from fastapi import APIRouter, Request, Form
from fastapi.templating import Jinja2Templates
from fastapi.responses import JSONResponse
import os
import json
import pandas as pd
from datetime import datetime

# --- CONFIGURATION ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(BASE_DIR)
DB_PATH = os.path.join(PROJECT_ROOT, "db")

# New Data Files
REGISTRY_FILE = os.path.join(PROJECT_ROOT, "student_registry.json")
ATTENDANCE_LOG = os.path.join(PROJECT_ROOT, "attendance_detailed.csv")

router = APIRouter(prefix="/qr", tags=["qr"])
templates = Jinja2Templates(directory=os.path.join(BASE_DIR, "templates"))

# --- HELPER: SYNC REGISTRY ---
# Reads your existing Face DB and creates a QR Registry
def sync_registry():
    registry = {}
    if os.path.exists(REGISTRY_FILE):
        try:
            with open(REGISTRY_FILE, "r") as f:
                registry = json.load(f)
        except:
            registry = {}

    # Scan DB folder for new students
    if os.path.exists(DB_PATH):
        for folder in os.listdir(DB_PATH):
            if "_" in folder:
                # Format is usually Name_ID
                parts = folder.split("_")
                student_id = parts[-1]
                name = "_".join(parts[:-1])
                
                if student_id not in registry:
                    # Assign a simple QR code (e.g., "STU-101")
                    registry[student_id] = {
                        "name": name,
                        "qr_code": f"STU-{student_id}",
                        "id": student_id
                    }
    
    # Save back
    with open(REGISTRY_FILE, "w") as f:
        json.dump(registry, f, indent=4)
    return registry

# --- HELPER: MARK ATTENDANCE ---
def mark_attendance(student_id, method):
    # 1. Load Registry to get Name
    registry = sync_registry()
    if student_id not in registry:
        return False, "Student not found"
    
    student_name = registry[student_id]["name"]
    
    # 2. Get Current Session (Date)
    now = datetime.now()
    session_id = now.strftime("%Y-%m-%d")
    timestamp = now.strftime("%H:%M:%S")

    # 3. Load or Create Log
    if os.path.exists(ATTENDANCE_LOG):
        df = pd.read_csv(ATTENDANCE_LOG)
    else:
        df = pd.DataFrame(columns=["Session", "Student_ID", "Name", "Time", "Method"])

    # 4. Check Duplicate (Idempotency)
    # Check if this student is already present in this session
    existing = df[(df["Session"] == session_id) & (df["Student_ID"] == student_id)]
    if not existing.empty:
        return True, "Already marked present"

    # 5. Append New Record
    new_row = {
        "Session": session_id,
        "Student_ID": student_id,
        "Name": student_name,
        "Time": timestamp,
        "Method": method
    }
    df = pd.concat([df, pd.DataFrame([new_row])], ignore_index=True)
    df.to_csv(ATTENDANCE_LOG, index=False)
    
    return True, f"Marked {student_name} present via {method}"

# --- ROUTES ---

@router.get("/dashboard")
def qr_dashboard_view(request: Request):
    registry = sync_registry()
    
    # Get today's attendance to show status
    status_map = {}
    if os.path.exists(ATTENDANCE_LOG):
        df = pd.read_csv(ATTENDANCE_LOG)
        session_id = datetime.now().strftime("%Y-%m-%d")
        today_records = df[df["Session"] == session_id]
        for _, row in today_records.iterrows():
            status_map[str(row["Student_ID"])] = {
                "time": row["Time"],
                "method": row["Method"]
            }

    return templates.TemplateResponse("qr_dashboard.html", {
        "request": request,
        "students": registry,
        "status_map": status_map,
        "date": datetime.now().strftime("%Y-%m-%d")
    })

@router.post("/scan")
def scan_qr(code: str = Form(...)):
    # 1. Find Student ID from QR Code
    registry = sync_registry()
    found_id = None
    for sid, data in registry.items():
        if data["qr_code"] == code:
            found_id = sid
            break
    
    if not found_id:
        return JSONResponse(status_code=404, content={"message": "Invalid QR Code"})

    # 2. Mark Attendance
    success, msg = mark_attendance(found_id, "QR_SCAN")
    return {"status": "success", "message": msg, "student": registry[found_id]["name"]}

@router.post("/manual")
def manual_override(student_id: str = Form(...)):
    success, msg = mark_attendance(student_id, "MANUAL_OVERRIDE")
    if success:
        return {"status": "success", "message": msg}
    return JSONResponse(status_code=400, content={"message": msg})