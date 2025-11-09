# db.py
import aiosqlite
import asyncio
from typing import Optional, List, Dict, Any

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS appointments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_name TEXT NOT NULL,
    doctor TEXT NOT NULL,
    datetime TEXT NOT NULL,
    phone TEXT,
    notes TEXT
);
"""

async def init_db(db_path: str = "appointments.db") -> None:
    """
    Initialize the appointments database and ensure schema exists.
    """
    async with aiosqlite.connect(db_path) as db:
        await db.execute(CREATE_TABLE_SQL)
        await db.commit()

async def insert_appointment(
    db_path: str,
    patient_name: str,
    doctor: str,
    datetime_iso: str,
    phone: Optional[str] = None,
    notes: Optional[str] = None,
) -> int:
    """
    Insert appointment and return inserted row id.
    """
    async with aiosqlite.connect(db_path) as db:
        cur = await db.execute(
            "INSERT INTO appointments (patient_name, doctor, datetime, phone, notes) VALUES (?, ?, ?, ?, ?)",
            (patient_name, doctor, datetime_iso, phone, notes),
        )
        await db.commit()
        rowid = cur.lastrowid
        await cur.close()
        return int(rowid)

async def cancel_appointment_by_id(db_path: str, appointment_id: int) -> bool:
    """
    Delete appointment by id. Returns True if a row was deleted.
    """
    async with aiosqlite.connect(db_path) as db:
        cur = await db.execute("DELETE FROM appointments WHERE id = ?", (appointment_id,))
        await db.commit()
        changes = db.total_changes
        await cur.close()
        return changes > 0

async def get_appointment(db_path: str, appointment_id: int) -> Optional[Dict[str, Any]]:
    """
    Return a single appointment as dict or None if not found.
    """
    async with aiosqlite.connect(db_path) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM appointments WHERE id = ?", (appointment_id,))
        row = await cur.fetchone()
        await cur.close()
        if row is None:
            return None
        return dict(row)

async def list_appointments(db_path: str, limit: int = 100, since_iso: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    List appointments. If since_iso is provided, returns rows with datetime >= since_iso.
    """
    query = "SELECT * FROM appointments"
    params: List[Any] = []
    if since_iso:
        query += " WHERE datetime >= ?"
        params.append(since_iso)
    query += " ORDER BY datetime ASC LIMIT ?"
    params.append(limit)

    async with aiosqlite.connect(db_path) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(query, params)
        rows = await cur.fetchall()
        await cur.close()
        return [dict(r) for r in rows]

# convenience synchronous wrappers for simple CLI usage (optional)
def init_db_sync(db_path: str = "appointments.db") -> None:
    asyncio.run(init_db(db_path))

def insert_appointment_sync(db_path: str, patient_name: str, doctor: str, datetime_iso: str, phone: Optional[str] = None, notes: Optional[str] = None) -> int:
    return asyncio.run(insert_appointment(db_path, patient_name, doctor, datetime_iso, phone, notes))

if __name__ == "__main__":
    # quick CLI init
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--init", action="store_true", help="Initialize DB")
    parser.add_argument("--db", default="appointments.db", help="DB path")
    args = parser.parse_args()
    if args.init:
        init_db_sync(args.db)
        print(f"Initialized {args.db}")
