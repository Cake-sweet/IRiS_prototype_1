import uvicorn
from fastapi import FastAPI, Request, UploadFile, Form, File
from fastapi.responses import FileResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
import os
import shutil
import requests
import socket
import qrcode

app = FastAPI()
templates = Jinja2Templates(directory="templates")

# --- CONFIG ---
DB_ROOT = "../database"
STUDENTS_DIR = f"{DB_ROOT}/students"
GPU_SERVER = "http://127.0.0.1:8001"

# Ensure folders exist
os.makedirs(STUDENTS_DIR, exist_ok=True)
os.makedirs("static", exist_ok=True)

# Mount static for QR codes
app.mount("/static", StaticFiles(directory="static"), name="static")
# Mount db to show class photos
app.mount("/db", StaticFiles(directory="../database"), name="db")

def get_lan_ip():
    """Tries to find the computer's WiFi IP address"""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # Connect to a public DNS to find our IP (doesn't send data)
        s.connect(('8.8.8.8', 80))
        IP = s.getsockname()[0]
    except:
        IP = '127.0.0.1'
    finally:
        s.close()
    return IP

@app.get("/")
def dashboard(request: Request):
    local_ip = get_lan_ip()
    student_url = f"http://{local_ip}:8002"
    
    # Generate QR
    qr = qrcode.make(student_url)
    qr.save("static/qr.png")

    return templates.TemplateResponse("index.html", {
        "request": request,
        "student_url": student_url,
        "lan_ip": local_ip
    })

@app.post("/add-student")
def add_student(
    name: str = Form(...), 
    student_id: str = Form(...), 
    files: list[UploadFile] = File(...)
):
    # Create a unique folder: e.g. "505_John"
    folder_name = f"{student_id}_{name}"
    student_path = os.path.join(STUDENTS_DIR, folder_name)
    os.makedirs(student_path, exist_ok=True)

    saved_count = 0
    for file in files:
        if file.filename:
            file_path = os.path.join(student_path, file.filename)
            with open(file_path, "wb") as f:
                shutil.copyfileobj(file.file, f)
            saved_count += 1
            
    return {"status": "success", "message": f"Registered {name} (ID: {student_id}) with {saved_count} photos."}

@app.post("/train-model")
def train_proxy():
    try:
        resp = requests.post(f"{GPU_SERVER}/train")
        return resp.json()
    except:
        return {"status": "error", "message": "GPU Server is Offline!"}

@app.post("/upload-class-photo")
def upload_class_proxy(file: UploadFile = File(...)):
    try:
        files = {'file': (file.filename, file.file, file.content_type)}
        resp = requests.post(f"{GPU_SERVER}/process-class-photo", files=files)
        return resp.json()
    except Exception as e:
        return {"status": "error", "message": str(e)}

@app.get("/download-csv")
def dl_csv():
    csv_path = f"{DB_ROOT}/attendance.csv"
    if os.path.exists(csv_path):
        return FileResponse(csv_path, filename="attendance.csv")
    return {"error": "No attendance data yet"}

if __name__ == "__main__":
    print("--- SERVER STARTING ---")
    print(f"Professor Dash: http://localhost:8000")
    uvicorn.run(app, host="0.0.0.0", port=8000)