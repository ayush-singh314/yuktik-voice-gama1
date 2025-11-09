"""
Minimal FastAPI + Socket.IO server for real-time DB update notifications.

This server emits 'db_update' events when appointments are inserted or deleted.
"""
import asyncio
from datetime import datetime
from typing import Optional, Dict, Any, List
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import socketio
import uvicorn

# Import db_patch to enable patching (this automatically patches db.py)
from db_patch import set_socket_emitter
import db_patch  # This import triggers the patching

# Import db functions for API endpoints
from db import list_appointments

# Create FastAPI app
fastapi_app = FastAPI(title="DB Update Server")

# CORS middleware - allow common localhost origins for development
fastapi_app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Create Socket.IO server - disable CORS for development
# Note: In production, you should restrict this to specific origins
sio = socketio.AsyncServer(
    cors_allowed_origins="*",  # Allow all origins for development (no CORS restriction)
    async_mode="asgi",
    logger=True,  # Enable for debugging connection issues
    engineio_logger=True,
    allow_upgrades=True,
    ping_timeout=60,
    ping_interval=25,
)

# Store socket instance for emission
socket_instance = sio

# Set the socket emitter for db_patch
def emit_db_update(operation: str, table: str, data: Dict[str, Any]):
    """Emit db_update event via Socket.IO (async, scheduled as task)"""
    payload = {
        "operation": operation,
        "table": table,
        "data": data,
        "timestamp": datetime.utcnow().isoformat() + "Z",
    }
    # Schedule emission as a background task
    async def _emit():
        try:
            await socket_instance.emit("db_update", payload)
            print(f"Emitted db_update: {payload}")
        except Exception as e:
            print(f"Error emitting db_update: {e}")
    
    # Try to get the running event loop and schedule the task
    try:
        loop = asyncio.get_running_loop()
        asyncio.create_task(_emit())
    except RuntimeError:
        # No event loop running - this shouldn't happen if server is running,
        # but handle it gracefully
        print(f"Warning: No event loop running, cannot emit db_update: {payload}")
        # Try to run in a new event loop (last resort)
        try:
            asyncio.run(_emit())
        except Exception as e:
            print(f"Error emitting db_update: {e}")

# Initialize the socket emitter in db_patch
# NOTE: db_patch already patches db.py on import, we just need to set the emitter
set_socket_emitter(emit_db_update)

# Database path (default to appointments.db in the same directory)
DB_PATH = "appointments.db"

# Define FastAPI routes
@fastapi_app.get("/")
async def root():
    return {"message": "DB Update Server", "status": "running"}

@fastapi_app.get("/api/data")
async def get_appointments_by_date(date: Optional[str] = None):
    """
    Get appointments for a specific date.
    If date is provided, returns appointments for that date (YYYY-MM-DD format).
    Otherwise, returns all appointments.
    """
    try:
        # Get all appointments
        all_appointments = await list_appointments(DB_PATH, limit=1000)
        
        # If date is provided, filter appointments for that date
        if date:
            # Parse the date and create start and end of day in ISO format
            date_obj = datetime.strptime(date, "%Y-%m-%d")
            start_of_day_str = date_obj.replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
            end_of_day_str = date_obj.replace(hour=23, minute=59, second=59, microsecond=999999).isoformat()
            
            # Filter appointments for the specific date (compare date part only)
            appointments = []
            for apt in all_appointments:
                apt_datetime_str = apt["datetime"]
                # Extract date part from datetime string (handle both with and without timezone)
                apt_date_str = apt_datetime_str.split("T")[0] if "T" in apt_datetime_str else apt_datetime_str.split(" ")[0]
                if apt_date_str == date:
                    appointments.append(apt)
        else:
            # Return all appointments
            appointments = all_appointments
        
        # Format response to match frontend expectations
        return {
            "records": appointments,
            "lastUpdated": datetime.utcnow().isoformat() + "Z",
            "date": date,
        }
    except Exception as e:
        print(f"Error fetching appointments: {e}")
        import traceback
        traceback.print_exc()
        return {
            "records": [],
            "lastUpdated": datetime.utcnow().isoformat() + "Z",
            "error": str(e),
        }

@fastapi_app.post("/test_emit")
async def test_emit():
    """Test endpoint to emit a sample db_update event"""
    sample_payload = {
        "operation": "insert",
        "table": "appointments",
        "data": {
            "id": 999,
            "patient_name": "Test Patient",
            "doctor": "Dr. Test",
            "datetime": datetime.utcnow().isoformat() + "Z",
            "phone": "123-456-7890",
            "notes": "Test appointment",
        },
        "timestamp": datetime.utcnow().isoformat() + "Z",
    }
    await socket_instance.emit("db_update", sample_payload)
    return {"status": "emitted", "payload": sample_payload}

# Define Socket.IO event handlers
@sio.event
async def connect(sid, environ):
    """Handle client connection - connection is accepted by default"""
    origin = environ.get('HTTP_ORIGIN', environ.get('HTTP_REFERER', 'Unknown'))
    print(f"Client connected: {sid} from {origin}")
    # Connection is accepted by default, no need to return anything

@sio.event
async def disconnect(sid):
    """Handle client disconnection"""
    print(f"Client disconnected: {sid}")

# Create the combined ASGI application
# This wraps both Socket.IO and FastAPI into a single ASGI app
app = socketio.ASGIApp(sio, fastapi_app)

if __name__ == "__main__":
    # Run with log level for debugging
    # Use app variable which is the combined Socket.IO + FastAPI app
    uvicorn.run(
        "server:app",  # Use string reference for proper reload support
        host="0.0.0.0", 
        port=8000, 
        reload=True,
        log_level="info"
    )
