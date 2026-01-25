import uvicorn
from fastapi import FastAPI, Request, UploadFile, File, Form  # <--- Added Form here
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import os
import csv
from datetime import datetime

app = FastAPI()

# --- PATH CONFIGURATION ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(BASE_DIR)
DB_DIR = os.path.join(PROJECT_ROOT, "database")
STUDENTS_DIR = os.path.join(DB_DIR, "students")
CSV_FILE = os.path.join(DB_DIR, "attendance.csv")

# Ensure database exists
os.makedirs(STUDENTS_DIR, exist_ok = True)

app.mount("/static", StaticFiles(directory = "static"), name = "static")
app.mount("/db", StaticFiles(directory = DB_DIR), name = "db")
templates = Jinja2Templates(directory = "templates")


# --- ROUTES ---

@app.get("/")
def dashboard(request: Request):
    # This URL should be your computer's IP address (e.g. http://192.168.x.x:8002)
    # So students can scan it with their phones.
    # For local testing, localhost is fine.
    return templates.TemplateResponse("index.html", {
        "request": request,
        "student_url": "http://localhost:8002"
    })


@app.get("/get-live-attendance")
def get_live_attendance():
    # 1. Get List of All Registered Students
    students = []
    if os.path.exists(STUDENTS_DIR):
        for item in os.listdir(STUDENTS_DIR):
            if os.path.isdir(os.path.join(STUDENTS_DIR, item)):
                # Parse "501_John" -> id: 501, name: John
                parts = item.split('_', 1)
                s_id = parts[0]
                s_name = parts[1] if len(parts) > 1 else item
                students.append({"id": s_id, "name": s_name, "present": False, "time": "-"})
    
    # 2. Read CSV and Update Status
    today_str = datetime.now().strftime("%Y-%m-%d")
    
    if os.path.exists(CSV_FILE):
        try:
            with open(CSV_FILE, "r") as f:
                reader = csv.reader(f)
                rows = list(reader)
                
                for row in rows:
                    if len(row) < 3: continue
                    # CSV Format: [Date, Time, Student_Full_ID, Method]
                    r_date = row[0].strip()
                    r_id_full = row[2].strip()
                    r_time = row[1].strip()
                    
                    if r_date == today_str:
                        # Extract "501" from "501_John"
                        r_id = r_id_full.split('_')[0]
                        
                        for s in students:
                            if s["id"] == r_id:
                                s["present"] = True
                                s["time"] = r_time
        except:
            pass
    
    return sorted(students, key = lambda x: x["id"])


# --- THE FIX: ROBUST MANUAL UPDATE ---
class ManualUpdate(BaseModel):
    student_id: str
    status: bool


@app.post("/manual-attendance")
def manual_attendance(update: ManualUpdate):
    today_str = datetime.now().strftime("%Y-%m-%d")
    now_time = datetime.now().strftime("%H:%M:%S")
    
    # 1. Find Full ID (e.g., find "501_John" using "501")
    full_id_str = update.student_id
    if os.path.exists(STUDENTS_DIR):
        for folder in os.listdir(STUDENTS_DIR):
            if folder.startswith(update.student_id + "_") or folder == update.student_id:
                full_id_str = folder
                break
    
    # 2. Read ALL rows
    rows = []
    if os.path.exists(CSV_FILE):
        with open(CSV_FILE, "r") as f:
            reader = csv.reader(f)
            rows = list(reader)
    
    # 3. Filter out THIS student's entry for TODAY
    # We keep everything else, but remove the old status for this specific student
    cleaned_rows = []
    if rows:
        cleaned_rows.append(rows[0])  # Keep Header
        for row in rows[1:]:
            if len(row) < 3: continue
            
            r_date = row[0].strip()
            r_id = row[2].strip().split('_')[0]
            
            # If it's TODAY and it's THIS STUDENT, skip it (delete old status)
            if r_date == today_str and r_id == update.student_id:
                continue
            
            cleaned_rows.append(row)
    else:
        cleaned_rows.append(["Date", "Time", "Student_ID", "Method"])
    
    # 4. If Status is TRUE, add the new "Present" row
    if update.status:
        cleaned_rows.append([today_str, now_time, full_id_str, "Manual"])
    
    # 5. Write everything back
    with open(CSV_FILE, "w", newline = "") as f:
        writer = csv.writer(f)
        writer.writerows(cleaned_rows)
    
    return {"status": "Updated", "id": update.student_id, "new_state": update.status}


# --- OTHER ROUTES ---
@app.post("/add-student")
async def add_student(name: str = Form(...), student_id: str = Form(...), files: list[UploadFile] = File(...)):
    folder_name = f"{student_id}_{name}"
    save_path = os.path.join(STUDENTS_DIR, folder_name)
    os.makedirs(save_path, exist_ok = True)
    for file in files:
        with open(os.path.join(save_path, file.filename), "wb") as f:
            f.write(await file.read())
    return {"message": f"Registered {name}"}


@app.post("/train-model")
async def train_proxy():
    import requests
    try:
        requests.post("http://127.0.0.1:8001/train")
        return {"status": "Training Started"}
    except:
        return {"status": "GPU Server Offline"}


@app.post("/upload-class-photo")
async def class_photo_proxy(file: UploadFile = File(...)):
    import requests
    files = {'file': (file.filename, file.file, file.content_type)}
    res = requests.post("http://127.0.0.1:8001/recognize-class", files = files)
    return res.json()


if __name__ == "__main__":
    uvicorn.run(app, host = "0.0.0.0", port = 8000)