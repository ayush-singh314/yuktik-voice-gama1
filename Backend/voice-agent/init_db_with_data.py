"""
Script to initialize SQLite database and populate it with 6 sample appointments.

This script creates the database and adds 6 appointments across different dates
so they appear as cards in the React frontend.
"""
import asyncio
import sys
from datetime import datetime, timedelta
from pathlib import Path

# Add the current directory to the path to import db module
sys.path.insert(0, str(Path(__file__).parent))

from db import init_db, insert_appointment

# Default database path
DB_PATH = "appointments.db"

# Sample appointments data
# Spread across different dates: today, tomorrow, day after tomorrow, and 3 more dates
SAMPLE_APPOINTMENTS = [
    {
        "patient_name": "John Doe",
        "doctor": "Dr. Sarah Smith",
        "datetime_iso": None,  # Will be set to today at 10:00 AM
        "phone": "555-0101",
        "notes": "Annual checkup"
    },
    {
        "patient_name": "Jane Smith",
        "doctor": "Dr. Michael Johnson",
        "datetime_iso": None,  # Will be set to today at 2:00 PM
        "phone": "555-0102",
        "notes": "Follow-up appointment"
    },
    {
        "patient_name": "Robert Brown",
        "doctor": "Dr. Sarah Smith",
        "datetime_iso": None,  # Will be set to tomorrow at 9:00 AM
        "phone": "555-0103",
        "notes": "Consultation"
    },
    {
        "patient_name": "Emily Davis",
        "doctor": "Dr. Michael Johnson",
        "datetime_iso": None,  # Will be set to tomorrow at 3:00 PM
        "phone": "555-0104",
        "notes": "Physical examination"
    },
    {
        "patient_name": "Michael Wilson",
        "doctor": "Dr. Sarah Smith",
        "datetime_iso": None,  # Will be set to day after tomorrow at 11:00 AM
        "phone": "555-0105",
        "notes": "Vaccination"
    },
    {
        "patient_name": "Sarah Martinez",
        "doctor": "Dr. Michael Johnson",
        "datetime_iso": None,  # Will be set to day after tomorrow at 4:00 PM
        "phone": "555-0106",
        "notes": "Lab results review"
    },
]

async def create_and_populate_db(db_path: str = DB_PATH):
    """
    Initialize the database and populate it with sample appointments.
    """
    print(f"Initializing database at {db_path}...")
    
    # Initialize the database (creates table if it doesn't exist)
    await init_db(db_path)
    print(f"Database initialized successfully.")
    
    # Get current date and time
    now = datetime.now()
    
    # Set up appointment times
    appointment_times = [
        now.replace(hour=10, minute=0, second=0, microsecond=0),  # Today 10:00 AM
        now.replace(hour=14, minute=0, second=0, microsecond=0),  # Today 2:00 PM
        (now + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0),  # Tomorrow 9:00 AM
        (now + timedelta(days=1)).replace(hour=15, minute=0, second=0, microsecond=0),  # Tomorrow 3:00 PM
        (now + timedelta(days=2)).replace(hour=11, minute=0, second=0, microsecond=0),  # Day after tomorrow 11:00 AM
        (now + timedelta(days=2)).replace(hour=16, minute=0, second=0, microsecond=0),  # Day after tomorrow 4:00 PM
    ]
    
    # Insert appointments
    print("\nInserting sample appointments...")
    inserted_ids = []
    
    for i, appointment in enumerate(SAMPLE_APPOINTMENTS):
        appointment["datetime_iso"] = appointment_times[i].isoformat()
        
        try:
            appt_id = await insert_appointment(
                db_path=db_path,
                patient_name=appointment["patient_name"],
                doctor=appointment["doctor"],
                datetime_iso=appointment["datetime_iso"],
                phone=appointment.get("phone"),
                notes=appointment.get("notes")
            )
            inserted_ids.append(appt_id)
            
            # Format datetime for display
            dt = datetime.fromisoformat(appointment["datetime_iso"])
            date_str = dt.strftime("%Y-%m-%d")
            time_str = dt.strftime("%I:%M %p")
            
            print(f"  ✓ Inserted appointment {appt_id}: {appointment['patient_name']} with {appointment['doctor']} on {date_str} at {time_str}")
        except Exception as e:
            print(f"  ✗ Failed to insert appointment for {appointment['patient_name']}: {e}")
    
    print(f"\n✓ Successfully inserted {len(inserted_ids)} appointments into the database.")
    print(f"\nDatabase file: {Path(db_path).absolute()}")
    print("\nAppointments are distributed across the following dates:")
    for i, dt in enumerate(appointment_times):
        date_str = dt.strftime("%Y-%m-%d")
        print(f"  - {date_str}: {SAMPLE_APPOINTMENTS[i]['patient_name']}")
    
    return inserted_ids

def main():
    """Main function to run the script."""
    import argparse
    
    parser = argparse.ArgumentParser(description="Initialize database with sample appointments")
    parser.add_argument(
        "--db",
        default=DB_PATH,
        help=f"Path to the database file (default: {DB_PATH})"
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Delete existing database and create a new one"
    )
    
    args = parser.parse_args()
    
    db_path = args.db
    
    # Check if database already exists
    if Path(db_path).exists() and not args.force:
        response = input(f"Database {db_path} already exists. Delete and recreate? (y/N): ")
        if response.lower() != 'y':
            print("Aborted.")
            return
        print(f"Deleting existing database {db_path}...")
        Path(db_path).unlink()
    
    # Run the async function
    try:
        inserted_ids = asyncio.run(create_and_populate_db(db_path))
        print("\n✓ Database initialization complete!")
        print("\nYou can now:")
        print("  1. Start the server: uvicorn server:app --port 8000 --reload")
        print("  2. Start the frontend: npm start (in frontend directory)")
        print("  3. View appointments in the React frontend calendar")
    except Exception as e:
        print(f"\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    main()

