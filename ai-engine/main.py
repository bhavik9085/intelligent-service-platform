from fastapi import FastAPI

app = FastAPI(title="Intelligent Service Platform AI Engine")

@app.get("/")
def read_root():
    return {"message": "Welcome to AI Engine"}
