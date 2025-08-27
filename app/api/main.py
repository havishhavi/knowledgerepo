# Main entrypoint for FastAPI
from fastapi import FastAPI
from app.api import endpoints

app = FastAPI(title="Smart Knowledge Repository")
app.include_router(endpoints.router)
