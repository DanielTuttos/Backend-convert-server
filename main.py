from fastapi import FastAPI, UploadFile, File, Header, HTTPException, Query, BackgroundTasks
from fastapi.responses import JSONResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware
from typing import List, Optional
import logging
import os
import shutil
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from manager import file_manager

app = FastAPI(title="Media Converter API")

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allow all origins for dev simplicity
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("main")

# Scheduler for cleanup
scheduler = AsyncIOScheduler()

@app.on_event("startup")
async def startup_event():
    scheduler.add_job(file_manager.cleanup_old_sessions, "interval", minutes=15)
    scheduler.start()

@app.post("/session")
async def create_session():
    """Create a new session ID for tracking uploads."""
    session_id = file_manager.create_session()
    return {"session_id": session_id}

@app.post("/upload")
async def upload_file(
    file: UploadFile = File(...),
    session_id: str = Header(..., alias="X-Session-ID")
):
    """
    Upload a file.
    Max size: 1GB.
    Max files per session: 20.
    """
    if not session_id:
        raise HTTPException(status_code=400, detail="X-Session-ID header is required")

    try:
        result = await file_manager.save_upload(session_id, file.filename, file)
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Upload error: {e}")
        raise HTTPException(status_code=500, detail="Internal server error during upload")

@app.get("/files")
async def list_files(session_id: str = Header(..., alias="X-Session-ID")):
    """List uploaded and converted files for the session."""
    if not session_id:
        raise HTTPException(status_code=400, detail="X-Session-ID header is required")
    
    return file_manager.get_session_files(session_id)

@app.post("/convert/file")
async def convert_file(
    filename: str,
    target_format: str,
    session_id: str = Header(..., alias="X-Session-ID")
):
    """Convert a specific file."""
    if not session_id:
        raise HTTPException(status_code=400, detail="X-Session-ID header is required")
    
    try:
        result = await file_manager.convert_file(session_id, filename, target_format)
        return result
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="File not found")
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/convert/batch")
async def convert_batch(
    target_format: str,
    session_id: str = Header(..., alias="X-Session-ID")
):
    """Convert all files in the session."""
    if not session_id:
        raise HTTPException(status_code=400, detail="X-Session-ID header is required")
    
    results = await file_manager.convert_batch(session_id, target_format)
    return {"results": results}

@app.get("/download/{filename}")
async def download_file(
    filename: str,
    session_id: str = Header(..., alias="X-Session-ID")
):
    """Download a converted file."""
    if not session_id:
        raise HTTPException(status_code=400, detail="X-Session-ID header is required")
        
    converted_dir = file_manager._get_session_converted_dir(session_id)
    file_path = converted_dir / filename
    
    if not file_path.exists():
         raise HTTPException(status_code=404, detail="File not found")
         
    return FileResponse(file_path, filename=filename)

@app.get("/download-all")
async def download_all(
    session_id: str = Header(..., alias="X-Session-ID")
):
    """Download all converted files as a zip."""
    if not session_id:
        raise HTTPException(status_code=400, detail="X-Session-ID header is required")
        
    converted_dir = file_manager._get_session_converted_dir(session_id)
    if not converted_dir.exists() or not any(converted_dir.iterdir()):
         raise HTTPException(status_code=404, detail="No converted files found")
    
    # Create zip archive
    zip_filename = f"converted_{session_id}"
    zip_path = shutil.make_archive(zip_filename, 'zip', converted_dir)
    
    # Schedule deletion of zip after sending? ideally yes.
    # For now, let's just return it and rely on some temp storage cleanup later or 
    # use background tasks to delete it.
    
    # We'll rely on temp file being in root and file_manager logic or clean it up explicitly via background task
    # A cleaner approach is to implement a background task to remove the zip after response.
    return FileResponse(zip_path, filename=f"converted_files.zip", background=BackgroundTask(os.remove, zip_path))

from starlette.background import BackgroundTask

