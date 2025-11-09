"""
DB patch module that wraps db.py write functions to emit Socket.IO events.

This module patches insert_appointment and cancel_appointment_by_id to emit
'db_update' events after successful database commits.

NOTE: This module automatically patches db.py when imported. The socket emitter
must be set via set_socket_emitter() before DB operations occur.
"""
from typing import Optional, Callable, Dict, Any
import db

# Import original DB functions before patching
original_insert_appointment = db.insert_appointment
original_cancel_appointment_by_id = db.cancel_appointment_by_id

# Socket emitter function (set by server.py)
_socket_emitter: Optional[Callable[[str, str, Dict[str, Any]], None]] = None

def set_socket_emitter(emitter: Callable[[str, str, Dict[str, Any]], None]):
    """Set the socket emitter function"""
    global _socket_emitter
    _socket_emitter = emitter

def _emit_update(operation: str, table: str, data: Dict[str, Any]):
    """Emit a db_update event if emitter is set (non-blocking)"""
    if _socket_emitter:
        try:
            # Call the emitter function which handles async scheduling
            _socket_emitter(operation, table, data)
        except Exception as e:
            # Don't fail DB operations if emission fails
            print(f"Warning: Failed to emit db_update: {e}")

async def patched_insert_appointment(
    db_path: str,
    patient_name: str,
    doctor: str,
    datetime_iso: str,
    phone: Optional[str] = None,
    notes: Optional[str] = None,
) -> int:
    """
    Patched version of insert_appointment that emits a db_update event after insert.
    """
    # Call original function
    row_id = await original_insert_appointment(
        db_path, patient_name, doctor, datetime_iso, phone, notes
    )
    
    # Fetch the inserted row to get full data
    try:
        row_data = await db.get_appointment(db_path, row_id)
        if row_data:
            # Emit update event in background (non-blocking)
            _emit_update("insert", "appointments", row_data)
    except Exception as e:
        # If fetching fails, at least emit the ID
        print(f"Warning: Could not fetch inserted row {row_id}: {e}")
        _emit_update("insert", "appointments", {"id": row_id})
    
    return row_id

async def patched_cancel_appointment_by_id(db_path: str, appointment_id: int) -> bool:
    """
    Patched version of cancel_appointment_by_id that emits a db_update event after delete.
    """
    # Fetch the row before deletion to include full data in event
    row_data = None
    try:
        row_data = await db.get_appointment(db_path, appointment_id)
    except Exception as e:
        print(f"Warning: Could not fetch appointment {appointment_id} before delete: {e}")
    
    # Call original function
    deleted = await original_cancel_appointment_by_id(db_path, appointment_id)
    
    # Emit update event if deletion was successful
    if deleted:
        if row_data:
            _emit_update("delete", "appointments", row_data)
        else:
            # At least emit the ID if we couldn't fetch the row
            _emit_update("delete", "appointments", {"id": appointment_id})
    
    return deleted

# Auto-patch db.py module when this module is imported
db.insert_appointment = patched_insert_appointment
db.cancel_appointment_by_id = patched_cancel_appointment_by_id

