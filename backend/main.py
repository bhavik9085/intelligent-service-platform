from fastapi import FastAPI

app = FastAPI(title="Intelligent Service Platform Backend")

@app.get("/")
def read_root():
    return {"message": "Welcome to Intelligent Service Platform API"}
