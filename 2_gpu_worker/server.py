import uvicorn
from fastapi import FastAPI, File, UploadFile
from fastapi.middleware.cors import CORSMiddleware
import shutil
import os
import cv2
import pandas as pd
from datetime import datetime
from deepface import DeepFace

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- 1. FORCE ABSOLUTE PATHS (The Fix) ---
# This finds exactly where your project is on the hard drive
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(BASE_DIR)
DB_PATH = os.path.join(PROJECT_ROOT, "db")
ATTENDANCE_FILE = os.path.join(PROJECT_ROOT, "attendance.csv")

# Create the folder if it's missing
os.makedirs(DB_PATH, exist_ok=True)

capture_flag = False

@app.get("/")
def home():
    return {"status": "GPU Worker Online", "saving_images_to": DB_PATH}

@app.post("/trigger-capture")
def trigger_capture():
    global capture_flag
    capture_flag = True
    print("📸 TRIGGER RECEIVED! Waiting for ESP32...")
    return {"status": "queued"}

@app.get("/check-command")
def check_command():
    global capture_flag
    if capture_flag:
        capture_flag = False
        return "1"
    return "0"

@app.post("/train")
def train_model():
    try:
        # Dummy find to initialize the AI
        DeepFace.find(img_path=os.path.join(BASE_DIR, "temp.jpg"), 
                      db_path=DB_PATH, model_name="VGG-Face", enforce_detection=False)
    except:
        pass
    return {"status": "Training Complete"}

@app.post("/process-class-photo")
async def process_class_photo(file: UploadFile = File(...)):
    # 1. Save incoming photo to a temporary file
    temp_path = os.path.join(BASE_DIR, "temp_class.jpg")
    with open(temp_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    
    print("📸 Analyzing photo...")

    found_names = []
    try:
        img = cv2.imread(temp_path)
        
        # 2. Run AI
        dfs = DeepFace.find(
            img_path=temp_path,
            db_path=DB_PATH,
            model_name="VGG-Face",
            enforce_detection=False
        )

        if len(dfs) > 0:
            for df in dfs:
                if not df.empty:
                    name = df.iloc[0]['identity'].split(os.sep)[-2]
                    found_names.append(name)
                    # Draw Box
                    x, y, w, h = int(df.iloc[0]['source_x']), int(df.iloc[0]['source_y']), int(df.iloc[0]['source_w']), int(df.iloc[0]['source_h'])
                    cv2.rectangle(img, (x, y), (x+w, y+h), (0, 255, 0), 4)
                    cv2.putText(img, name, (x, y-10), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)

        # 3. SAVE TO THE DB FOLDER (Critical Step)
        output_path = os.path.join(DB_PATH, "annotated_class.jpg")
        cv2.imwrite(output_path, img)
        print(f"✅ Image SAVED to: {output_path}")

    except Exception as e:
        print(f"❌ Error: {e}")
        # Even if AI fails, save the raw image so we see something
        output_path = os.path.join(DB_PATH, "annotated_class.jpg")
        shutil.copy(temp_path, output_path)

    return {"status": "Processed", "found": found_names}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8001)