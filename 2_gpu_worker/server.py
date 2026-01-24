import uvicorn
from fastapi import FastAPI, UploadFile, File, Form
from deepface import DeepFace
import os
import pickle
import shutil
import numpy as np
import cv2
from datetime import datetime
from scipy.spatial.distance import cosine

app = FastAPI()

# --- CONFIG ---
DB_ROOT = "../database"
STUDENTS_DIR = f"{DB_ROOT}/students"
EMBEDDINGS_FILE = f"{DB_ROOT}/embeddings.pkl"
ATTENDANCE_FILE = f"{DB_ROOT}/attendance.csv"
CLASS_OUTPUT_IMG = f"{DB_ROOT}/annotated_class.jpg"

os.makedirs(STUDENTS_DIR, exist_ok=True)

# --- MEMORY ---
# We load the model ONCE globally
print("⏳ Loading AI Models... (This takes time on first run)")
model_name = "Facenet512"
detector = "retinaface"
# Dummy call to initialize
try:
    DeepFace.represent(img_path=np.zeros((500,500,3), dtype=np.uint8), model_name=model_name, enforce_detection=False)
    print("✅ GPU Models Loaded")
except:
    pass

def load_embeddings():
    if os.path.exists(EMBEDDINGS_FILE):
        with open(EMBEDDINGS_FILE, "rb") as f:
            return pickle.load(f)
    return {}

# --- ENDPOINTS ---

@app.post("/train")
def train_model():
    """Reads student folders and generates embeddings.pkl"""
    embeddings = {}
    
    if not os.path.exists(STUDENTS_DIR):
        return {"status": "error", "msg": "No students folder"}

    for student in os.listdir(STUDENTS_DIR):
        student_path = os.path.join(STUDENTS_DIR, student)
        if os.path.isdir(student_path):
            embeddings[student] = []
            for img_name in os.listdir(student_path):
                img_path = os.path.join(student_path, img_name)
                try:
                    # Generate vector
                    vec = DeepFace.represent(
                        img_path=img_path,
                        model_name=model_name,
                        detector_backend=detector,
                        enforce_detection=False
                    )[0]["embedding"]
                    embeddings[student].append(vec)
                except Exception as e:
                    print(f"Skipped {img_name}: {e}")

    with open(EMBEDDINGS_FILE, "wb") as f:
        pickle.dump(embeddings, f)
    
    return {"status": "success", "count": len(embeddings)}

@app.post("/verify-selfie")
async def verify_selfie(file: UploadFile = File(...)):
    """Receives a selfie, compares against embeddings.pkl"""
    # 1. Save temp
    temp_path = "temp_selfie.jpg"
    with open(temp_path, "wb") as f:
        shutil.copyfileobj(file.file, f)

    try:
        # 2. Get embedding
        target_emb = DeepFace.represent(
            img_path=temp_path,
            model_name=model_name,
            detector_backend=detector,
            enforce_detection=True
        )[0]["embedding"]

        # 3. Compare
        db = load_embeddings()
        best_match = None
        best_score = 0.4 # Threshold (Lower is better for Cosine)

        for name, vectors in db.items():
            for vec in vectors:
                score = cosine(target_emb, vec)
                if score < best_score:
                    best_score = score
                    best_match = name
        
        if best_match:
            mark_attendance(best_match, "Selfie")
            return {"match": True, "student": best_match}
        else:
            return {"match": False}

    except Exception as e:
        return {"match": False, "error": str(e)}

@app.post("/process-class-photo")
async def process_class(file: UploadFile = File(...)):
    """Annotates a group photo and marks attendance"""
    # 1. Save and Load
    temp_path = "temp_class.jpg"
    with open(temp_path, "wb") as f:
        shutil.copyfileobj(file.file, f)
    
    img = cv2.imread(temp_path)
    
    # 2. Find Faces
    # DeepFace.find is high-level but we need boxes for annotation, so we use a loop
    try:
        faces = DeepFace.extract_faces(img_path=temp_path, detector_backend=detector, enforce_detection=False)
    except:
        return {"status": "no_faces"}

    db = load_embeddings()
    found_students = set()

    # 3. Recognize Each Face
    for face_obj in faces:
        face_img = face_obj["face"]
        # DeepFace extract returns normalized floats (0-1), represent expects uint8 (0-255)
        if face_img.max() <= 1:
            face_img = (face_img * 255).astype(np.uint8)
            # Revert BGR/RGB if needed, but deepface handles numpy arrays well
            face_img = face_img[:, :, ::-1] # RGB to BGR for cv2

        try:
            vec = DeepFace.represent(img_path=face_img, model_name=model_name, enforce_detection=False)[0]["embedding"]
            
            # Match
            best_match = "Unknown"
            best_score = 0.45
            
            for name, vectors in db.items():
                for v in vectors:
                    score = cosine(vec, v)
                    if score < best_score:
                        best_score = score
                        best_match = name
            
            # Annotate
            area = face_obj["facial_area"]
            x, y, w, h = area['x'], area['y'], area['w'], area['h']
            
            color = (0, 0, 255) # Red
            if best_match != "Unknown":
                color = (0, 255, 0) # Green
                found_students.add(best_match)
            
            cv2.rectangle(img, (x, y), (x+w, y+h), color, 2)
            cv2.putText(img, best_match, (x, y-10), cv2.FONT_HERSHEY_SIMPLEX, 0.9, color, 2)

        except:
            continue

    # 4. Save Output
    cv2.imwrite(CLASS_OUTPUT_IMG, img)
    
    # 5. Mark Attendance
    for s in found_students:
        mark_attendance(s, "ClassPhoto")

    return {"status": "success", "found": list(found_students)}

def mark_attendance(name, method):
    now = datetime.now()
    date_str = now.strftime("%Y-%m-%d")
    time_str = now.strftime("%H:%M:%S")
    
    # Simple append
    with open(ATTENDANCE_FILE, "a") as f:
        f.write(f"{date_str},{time_str},{name},{method}\n")

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8001)