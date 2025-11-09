# Real-time DB Update Server

This directory contains a minimal real-time backend that emits Socket.IO events when database rows change.

## Setup

### Backend

Install required dependencies:

```bash
pip install fastapi "python-socketio[asyncio_server]" uvicorn aiosqlite
```

### Initialize Database with Sample Data

To create the database and populate it with 6 sample appointments:

```bash
python init_db_with_data.py
```

Or with options:

```bash
# Use a custom database path
python init_db_with_data.py --db my_appointments.db

# Force recreate existing database
python init_db_with_data.py --force
```

This will create `appointments.db` with 6 appointments distributed across:
- Today (2 appointments)
- Tomorrow (2 appointments)
- Day after tomorrow (2 appointments)

### Run the server:

```bash
uvicorn server:app --port 8000 --reload
```

Or directly:

```bash
python server.py
```

The server will:
- Run on `http://localhost:8000`
- Accept Socket.IO connections
- Serve API endpoints at `/api/data?date=YYYY-MM-DD` to get appointments by date
- Emit `db_update` events when appointments are inserted or deleted
- Allow CORS from `http://localhost:3000`

### API Endpoints

- `GET /` - Server status
- `GET /api/data?date=YYYY-MM-DD` - Get appointments for a specific date
- `POST /test_emit` - Emit a test db_update event

### Frontend

The frontend socket client is already configured in `frontend/src/services/socket.js` and automatically connects when the app starts.

Start the frontend:

```bash
cd frontend
npm install  # if not already done
npm start    # or npm run dev
```

Visit `http://localhost:3000` and watch the browser console for `db_update` events.

## Testing

### Test Endpoint

You can test the socket emission by calling the test endpoint:

```bash
curl -X POST http://localhost:8000/test_emit
```

This will emit a sample `db_update` event that should appear in the frontend console.

### Testing DB Updates

To test actual DB updates:

1. Ensure the server is running (this patches `db.py` functions)
2. Use `agent.py` or any code that calls `insert_appointment` or `cancel_appointment_by_id` from `db.py`
3. The patched functions will automatically emit socket events after successful DB operations

**NOTE**: For the patching to work, `db_patch` must be imported before `db` functions are called. The server.py automatically does this. If you're running agent.py separately, you may need to import `db_patch` at the top of agent.py or ensure the server is running first.

## Architecture

### Files

- **server.py**: FastAPI + Socket.IO server that emits `db_update` events
- **db_patch.py**: Patches `db.py` write functions to emit events after commits
- **db.py**: Original database module (not modified, but patched at runtime)

### Event Payload

The `db_update` event has the following structure:

```json
{
  "operation": "insert" | "update" | "delete",
  "table": "appointments",
  "data": {
    "id": 1,
    "patient_name": "John Doe",
    "doctor": "Dr. Smith",
    "datetime": "2024-01-15T10:00:00Z",
    "phone": "123-456-7890",
    "notes": "Regular checkup"
  },
  "timestamp": "2024-01-15T10:00:00Z"
}
```

### Database Schema

**Table**: `appointments`

- `id` (INTEGER PRIMARY KEY)
- `patient_name` (TEXT NOT NULL)
- `doctor` (TEXT NOT NULL)
- `datetime` (TEXT NOT NULL)
- `phone` (TEXT, optional)
- `notes` (TEXT, optional)

### Patched Functions

- `insert_appointment()` - Emits `db_update` with `operation: "insert"` after successful insert
- `cancel_appointment_by_id()` - Emits `db_update` with `operation: "delete"` after successful delete

**NOTE**: Currently, there is no `UPDATE` operation in `db.py`. If you add one later, you'll need to patch it in `db_patch.py`.

## Assumptions

1. **Function Names**: The patched functions are `insert_appointment` and `cancel_appointment_by_id` (as found in `db.py`)
2. **Table Name**: The table is `appointments` (as defined in `CREATE_TABLE_SQL`)
3. **Schema**: Columns match the schema in `db.py` (id, patient_name, doctor, datetime, phone, notes)
4. **Process Model**: The server and agent can run in the same Python process, or agent.py imports db_patch before using db functions
5. **No UPDATE operations**: Currently no update function exists; only INSERT and DELETE are patched

## Troubleshooting

- **No events received**: Check that the server is running and the frontend is connected (check browser console)
- **Events not emitted on DB changes**: Ensure `db_patch` is imported before `db` functions are called
- **CORS errors**: Verify the server allows `http://localhost:3000` in CORS settings
- **Connection errors**: Check that the server is running on port 8000 and the frontend connects to the correct URL

