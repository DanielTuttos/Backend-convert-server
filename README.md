# Media Converter Server

A FastAPI-based server for uploading and converting video/audio files using FFmpeg.

## Features
- **Upload**: Supports up to 20 files per session, max 1GB per file.
- **Convert**: Convert video/audio to various formats (mp4, mkv, avi, mp3, etc.).
- **Download**: Download individual converted files or a ZIP of all converted files.
- **Auto-Cleanup**: Files and sessions are automatically deleted 1 hour after creation.
- **Dockerized**: Runs in a container with FFmpeg pre-installed.

## Prerequisites
- Docker
- Docker Compose

## Quick Start
1.  **Build and Run**:
    ```bash
    docker-compose up --build
    ```
    The server will start at `http://localhost:8000`.

2.  **API Documentation**:
    Visit `http://localhost:8000/docs` for the interactive Swagger UI.

## Usage Guide (API Workflow)

### 1. Create a Session
Start by creating a session to get a `session_id`.
- **Endpoint**: `POST /session`
- **Response**: `{"session_id": "uuid..."}`

### 2. Upload Files
Upload files using the `session_id`.
- **Endpoint**: `POST /upload`
- **Header**: `X-Session-ID: <your_session_id>`
- **Body**: `multipart/form-data` with `file` field.

### 3. Check Files
See what you have uploaded.
- **Endpoint**: `GET /files`
- **Header**: `X-Session-ID: <your_session_id>`

### 4. Convert Files
Convert a specific file or all files.
- **Endpoint**: `POST /convert/file`
  - **Query Params**: `filename` (e.g., `video.mp4`), `target_format` (e.g., `mp3`)
- **Endpoint**: `POST /convert/batch`
  - **Query Params**: `target_format` (e.g., `mkv`)

### 5. Download
- **Single File**: `GET /download/{filename}`
- **All Files (ZIP)**: `GET /download-all`

## Configuration
- **Cleanup Interval**: Checks every 15 minutes for sessions older than 60 minutes.
- **Limits**: 1GB per file, 20 files per session.
