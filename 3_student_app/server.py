import uvicorn
from fastapi import FastAPI, Request, UploadFile, File
from fastapi.templating import Jinja2Templates
import requests

app = FastAPI()
templates = Jinja2Templates(directory="templates")

GPU_SERVER = "http://127.0.0.1:8001"

@app.get("/")
def login(request: Request):
    return templates.TemplateResponse("login.html", {"request": request})

@app.post("/verify")
def verify_proxy(file: UploadFile = File(...)):
    # Proxy the selfie to the GPU server for checking
    try:
        files = {'file': (file.filename, file.file, file.content_type)}
        resp = requests.post(f"{GPU_SERVER}/verify-selfie", files=files)
        return resp.json()
    except:
        return {"match": False, "error": "System Offline"}

if __name__ == "__main__":
    # Host 0.0.0.0 is crucial for phone access
    uvicorn.run(app, host="0.0.0.0", port=8002)