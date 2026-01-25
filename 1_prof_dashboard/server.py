import uvicorn
from fastapi import FastAPI, Request, File, UploadFile, Form
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import FileResponse
import shutil
import os
import requests
import socket

# --- NEW MODULE IMPORT ---
# This connects the new QR & Manual Attendance system
from qr_attendance import router as qr_router 
# -------------------------

app = FastAPI()

# --- INCLUDE NEW ROUTES ---
# This enables the /qr/dashboard URL
app.include_router(qr_router)
# --------------------------

# --- FORCE ABSOLUTE PATHS (Do not change) ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(BASE_DIR)
DB_PATH = os.path.join(PROJECT_ROOT, "db")
ATTENDANCE_FILE = os.path.join(PROJECT_ROOT, "attendance.csv")

os.makedirs(DB_PATH, exist_ok=True)

# --- MOUNT FOLDERS ---
app.mount("/static", StaticFiles(directory=os.path.join(BASE_DIR, "static")), name="static")
app.mount("/db", StaticFiles(directory=DB_PATH), name="db")
templates = Jinja2Templates(directory=os.path.join(BASE_DIR, "templates"))

# --- NETWORK CONFIG ---
hostname = socket.gethostname()
LAN_IP = socket.gethostbyname(hostname)
try:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.connect(("8.8.8.8", 80))
    LAN_IP = s.getsockname()[0]
    s.close()
except:
    pass

GPU_SERVER = "http://localhost:8001"

# --- ROUTES ---

@app.get("/")
def read_root(request: Request):
    return templates.TemplateResponse("index.html", {
        "request": request, 
        "student_url": f"http://{LAN_IP}:8000/student-portal",
        "lan_ip": LAN_IP
    })

@app.post("/remote-trigger")
def remote_trigger_proxy():
    try:
        requests.post(f"{GPU_SERVER}/trigger-capture")
        return {"status": "Triggered"}
    except:
        return {"status": "Error connecting to GPU"}

@app.post("/add-student")
async def add_student(name: str = Form(...), student_id: str = Form(...), files: list[UploadFile] = File(...)):
    student_folder = os.path.join(DB_PATH, f"{name}_{student_id}")
    os.makedirs(student_folder, exist_ok=True)
    
    count = 0
    for file in files:
        file_location = os.path.join(student_folder, file.filename)
        with open(file_location, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        count += 1
        
    return {"message": f"Registered {name} with {count} photos"}

@app.post("/upload-class-photo")
async def upload_class_photo(file: UploadFile = File(...)):
    files = {'file': (file.filename, file.file, file.content_type)}
    try:
        res = requests.post(f"{GPU_SERVER}/process-class-photo", files=files)
        return res.json()
    except:
        return {"error": "GPU Server Offline"}

@app.post("/train-model")
def train_model_proxy():
    try:
        requests.post(f"{GPU_SERVER}/train")
        return {"status": "Training Started"}
    except:
        return {"status": "GPU Server Offline"}

@app.get("/download-csv")
def download_csv():
    if os.path.exists(ATTENDANCE_FILE):
        return FileResponse(ATTENDANCE_FILE, media_type='text/csv', filename="attendance.csv")
    return {"error": "No attendance data yet"}

# --- STUDENT PORTAL ROUTE ---
@app.get("/student-portal")
def student_portal(request: Request):
    return templates.TemplateResponse("student_portal.html", {"request": request})
if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)