import os
import shutil
import uuid
import time
import logging
from pathlib import Path
from typing import List, Dict, Optional
from datetime import datetime, timedelta
import ffmpeg
import asyncio

# Configuration
UPLOAD_ROOT = Path("uploads")
CONVERTED_ROOT = Path("converted")
MAX_FILE_SIZE = 1024 * 1024 * 1024  # 1GB
MAX_FILES_PER_SESSION = 20

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class FileManager:
    def __init__(self):
        UPLOAD_ROOT.mkdir(parents=True, exist_ok=True)
        CONVERTED_ROOT.mkdir(parents=True, exist_ok=True)

    def _get_session_upload_dir(self, session_id: str) -> Path:
        return UPLOAD_ROOT / session_id

    def _get_session_converted_dir(self, session_id: str) -> Path:
        return CONVERTED_ROOT / session_id

    def create_session(self) -> str:
        """Generates a new session ID."""
        return str(uuid.uuid4())

    def get_session_files(self, session_id: str) -> Dict[str, List[str]]:
        """Returns a list of uploaded and converted files for a session."""
        upload_dir = self._get_session_upload_dir(session_id)
        converted_dir = self._get_session_converted_dir(session_id)

        uploaded = [f.name for f in upload_dir.iterdir()] if upload_dir.exists() else []
        converted = [f.name for f in converted_dir.iterdir()] if converted_dir.exists() else []
        
        return {
            "uploaded": uploaded,
            "converted": converted
        }

    async def save_upload(self, session_id: str, filename: str, file_obj) -> Dict:
        """Saves an uploaded file to the session directory."""
        upload_dir = self._get_session_upload_dir(session_id)
        upload_dir.mkdir(parents=True, exist_ok=True)
        
        # Check file count
        if len(list(upload_dir.iterdir())) >= MAX_FILES_PER_SESSION:
            raise ValueError(f"Max {MAX_FILES_PER_SESSION} files allowed per session")

        # Create destination path
        file_path = upload_dir / filename
        
        # Write file with size limit check
        size = 0
        try:
            with open(file_path, "wb") as buffer:
                while chunk := await file_obj.read(1024 * 1024):  # 1MB chunks
                    size += len(chunk)
                    if size > MAX_FILE_SIZE:
                        raise  ValueError("File size exceeds 1GB limit")
                    buffer.write(chunk)
        except ValueError as e:
            # Cleanup partially written file
            if file_path.exists():
                file_path.unlink()
            raise e
        except Exception as e:
            if file_path.exists():
                file_path.unlink()
            raise e

        logger.info(f"Saved {filename} for session {session_id}, size: {size}")
        return {"filename": filename, "size": size, "path": str(file_path)}

    def cleanup_old_sessions(self, max_age_minutes: int = 60):
        """Deletes sessions older than max_age_minutes."""
        now = time.time()
        # Scan uploads
        for session_dir in UPLOAD_ROOT.iterdir():
            if not session_dir.is_dir():
                continue
            
            # Check modification time
            if now - session_dir.stat().st_mtime > max_age_minutes * 60:
                logger.info(f"Cleaning up old session: {session_dir.name}")
                try:
                    shutil.rmtree(session_dir)
                    converted_dir = self._get_session_converted_dir(session_dir.name)
                    if converted_dir.exists():
                        shutil.rmtree(converted_dir)
                except Exception as e:
                    logger.error(f"Error cleaning up session {session_dir.name}: {e}")

    async def convert_file(self, session_id: str, filename: str, target_format: str) -> Dict:
        """Converts a single file to target format."""
        upload_dir = self._get_session_upload_dir(session_id)
        converted_dir = self._get_session_converted_dir(session_id)
        converted_dir.mkdir(parents=True, exist_ok=True)

        input_path = upload_dir / filename
        if not input_path.exists():
            raise FileNotFoundError(f"File {filename} not found")

        # Construct output filename
        name_stem = input_path.stem
        output_filename = f"{name_stem}.{target_format}"
        output_path = converted_dir / output_filename
        
        # Check if already converted
        if output_path.exists():
             return {"filename": output_filename, "path": str(output_path), "cached": True}

        # Run conversion in thread pool to avoid blocking async loop
        try:
            # Simple conversion: ffmpeg -i input -y output
            # We can run this in a thread executor
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(None, self._run_ffmpeg, str(input_path), str(output_path))
            
            return {"filename": output_filename, "path": str(output_path), "cached": False}
        except ffmpeg.Error as e:
            logger.error(f"FFmpeg error: {e.stderr.decode() if e.stderr else str(e)}")
            raise RuntimeError(f"Conversion failed: {e.stderr.decode() if e.stderr else str(e)}")
        except Exception as e:
             logger.error(f"Conversion error: {e}")
             raise e

    def _run_ffmpeg(self, input_path: str, output_path: str):
        """Helper to run ffmpeg synchronously."""
        (
            ffmpeg
            .input(input_path)
            .output(output_path)
            .overwrite_output()
            .run(capture_stdout=True, capture_stderr=True)
        )

    async def convert_batch(self, session_id: str, target_format: str) -> List[Dict]:
        """Converts all files in session to target format."""
        files = self.get_session_files(session_id)["uploaded"]
        results = []
        for f in files:
            try:
                res = await self.convert_file(session_id, f, target_format)
                results.append(res)
            except Exception as e:
                 logger.error(f"Failed to convert {f}: {e}")
                 results.append({"filename": f, "error": str(e)})
        return results

file_manager = FileManager()
