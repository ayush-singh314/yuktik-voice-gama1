# Agent Prompts Implementation - Complete Guide

## Overview

Created comprehensive, production-ready prompts for all three agents that handle edge cases, prevent repeated questions, and ensure smooth conversational flow.

## Files Created/Modified

### 1. **propmts/supervisor_prompt.py** ✅ UPDATED
**Role:** Asha - Supervisor Agent (First point of contact)

**Key Features:**
- Greets caller and asks for name ONCE
- Stores name using `set_user_info()` 
- Recognizes returning callers ("Welcome back, <name>!")
- Routes to appropriate agent without asking for confirmation
- NEVER asks for name again if already stored
- Handles unclear intents gracefully

**Functions:**
- `set_user_info(name, phone)` - Store caller info
- `transfer_to_appointment()` - Route to appointment agent
- `transfer_to_support()` - Route to support agent

**Flow:**
```
1. Check if name is known
   - Known: "Welcome back, <name>!"
   - Unknown: "Hello, this is Asha. May I know your name?"
2. Store name with set_user_info()
3. Ask what they need
4. Transfer immediately (no confirmation needed)
```

### 2. **propmts/support_prompt.py** ✅ NEW
**Role:** Support Agent (General clinic queries)

**Key Features:**
- ALWAYS calls `support_rag(query)` for ANY question
- Provides complete, accurate answers from knowledge base
- Handles multiple questions in one session
- NEVER offers to transfer unless explicitly requested
- Warm, helpful tone

**Functions:**
- `support_rag(query)` - Retrieve info from knowledge base (USE FOR EVERY QUESTION)
- `transfer_to_supervisor()` - Only if caller explicitly requests

**Flow:**
```
1. Greet: "Hello! I'm here to help answer your questions about Digitix Clinic."
2. For EVERY question → Call support_rag(query)
3. Provide complete answer from retrieved docs
4. Ask: "Is there anything else I can help you with?"
5. Repeat or end politely
```

### 3. **propmts/appointment_prompt.py** ✅ NEW
**Role:** Appointment Agent (Booking, availability, scheduling)

**Key Features:**
- Calls `query_doctor_availability(query)` for availability questions
- Collects info ONE question at a time
- Stores patient name/phone with `set_user_info()`
- NEVER asks same question twice
- CONFIRMS all details before booking
- Only books after confirmation
- Provides clear appointment ID

**Functions:**
- `query_doctor_availability(query)` - Get doctor schedules
- `set_user_info(name, phone)` - Store patient info
- `book_appointment(appointment_data)` - Book with JSON
- `cancel_appointment(appointment_id)` - Cancel booking
- `list_patient_appointments(patient_name)` - View appointments
- `transfer_to_supervisor()` / `transfer_to_support()` - Only if requested

**Flow:**
```
1. If availability question → Call query_doctor_availability()
2. Collect info ONE at a time:
   - Patient name (store with set_user_info)
   - Doctor name
   - Date/time (convert to ISO 8601: "2025-11-10T14:30:00+05:30")
   - Phone number (store with set_user_info)
3. CONFIRM: "Let me confirm: <name> with <doctor> on <date> at <time>. Correct?"
4. If YES → Call book_appointment() with complete JSON
5. Provide confirmation with appointment ID
```

### 4. **agent.py** ✅ UPDATED

**Changes Made:**
```python
# Lines 32-35: Import prompts
from propmts.supervisor_prompt import AGENT_INSTRUCTIONS as SUPERVISOR_INSTRUCTIONS
from propmts.support_prompt import AGENT_INSTRUCTIONS as SUPPORT_INSTRUCTIONS
from propmts.appointment_prompt import AGENT_INSTRUCTIONS as APPOINTMENT_INSTRUCTIONS

# Line 194: SupervisorAgent uses SUPERVISOR_INSTRUCTIONS
instructions=SUPERVISOR_INSTRUCTIONS,

# Line 244: SupportAgent uses SUPPORT_INSTRUCTIONS
instructions=SUPPORT_INSTRUCTIONS,

# Line 295: AppointmentAgent uses APPOINTMENT_INSTRUCTIONS
instructions=APPOINTMENT_INSTRUCTIONS,

# Lines 203-207: Simplified on_enter to let prompt handle greeting
async def on_enter(self) -> None:
    await super().on_enter()
    await self.session.generate_reply()
```

## Edge Cases Handled

### 1. **Repeated Questions** ✅
**Problem:** Agent asks for name/phone multiple times

**Solution:**
- Supervisor stores name with `set_user_info()` immediately
- Appointment agent stores name/phone when first provided
- Prompts explicitly state: "NEVER ask for the same information twice"
- UserData persists across agent transfers

### 2. **Returning Callers** ✅
**Problem:** Agent doesn't recognize returning callers

**Solution:**
- Supervisor checks if `user_name` exists
- If exists: "Welcome back, <name>!"
- If not: Asks for name and stores it

### 3. **Unnecessary Transfers** ✅
**Problem:** Agent offers to transfer too often

**Solution:**
- Prompts state: "NEVER offer to transfer unless explicitly requested"
- Supervisor transfers immediately without asking for confirmation
- Support/Appointment only transfer if caller explicitly asks

### 4. **Incomplete Bookings** ✅
**Problem:** Agent books without all information

**Solution:**
- Prompt explicitly lists ALL required fields
- States: "DO NOT call book_appointment until you have ALL required fields AND confirmation"
- Includes confirmation step before booking

### 5. **Unclear Datetime Format** ✅
**Problem:** LLM generates wrong datetime format

**Solution:**
- Prompt includes explicit format: "YYYY-MM-DDTHH:MM:SS+05:30"
- Provides examples:
  - "Tomorrow at 2 PM" → "2025-11-08T14:00:00+05:30"
  - "Next Monday 10:30 AM" → "2025-11-11T10:30:00+05:30"

### 6. **Not Using RAG** ✅
**Problem:** Agent says "I don't have information" without checking RAG

**Solution:**
- Support prompt: "ALWAYS call support_rag(query) for ANY question"
- Appointment prompt: "ALWAYS call query_doctor_availability(query) when asked about schedules"
- Explicit instruction: "If RAG returns information, USE IT"

### 7. **Multiple Questions at Once** ✅
**Problem:** Agent asks "What's your name, doctor, and date?"

**Solution:**
- All prompts state: "Ask ONE question at a time"
- Appointment prompt shows step-by-step collection

### 8. **No Confirmation Before Booking** ✅
**Problem:** Agent books without confirming details

**Solution:**
- Appointment prompt includes explicit confirmation step
- Example: "Let me confirm: <name> with <doctor> on <date> at <time>. Is that correct?"
- Only proceeds to booking after "Yes"

## Conversational Flow Examples

### Example 1: First-Time Appointment Booking
```
Supervisor: Hello, this is Asha from Digitix Clinic. May I know your name?
User: Rajesh Kumar
Supervisor: [Calls set_user_info(name="Rajesh Kumar")]
Supervisor: Thank you, Rajesh. How can I assist you today?
User: I want to book an appointment.
Supervisor: Let me transfer you to our appointment booking agent.
[Transfer to AppointmentAgent]

Appointment: Hello! I'm here to help you book an appointment. Which doctor would you like to see?
User: Dr. Sameer Kulkarni
Appointment: What date and time would work best for you?
User: Tomorrow at 2 PM
Appointment: May I have your phone number for confirmation?
User: 9876543210
Appointment: [Calls set_user_info(phone="9876543210")]
Appointment: Let me confirm: Rajesh Kumar with Dr. Sameer Kulkarni tomorrow at 2:00 PM. Is that correct?
User: Yes
Appointment: [Calls book_appointment(...)]
Appointment: Appointment confirmed! Your appointment ID is 123...
```

### Example 2: Returning Caller - Support Query
```
Supervisor: Welcome back, Priya! How can I help you today?
User: What are your clinic hours?
Supervisor: Let me transfer you to our support agent.
[Transfer to SupportAgent]

Support: Hello! I'm here to help answer your questions. What would you like to know?
User: What are your clinic hours?
Support: [Calls support_rag(query="What are your clinic hours?")]
Support: Our clinic is open Monday to Saturday from 9:00 AM to 6:00 PM. We're closed on Sundays. Is there anything else I can help you with?
User: Do you accept insurance?
Support: [Calls support_rag(query="Do you accept insurance?")]
Support: Yes, we accept most major insurance providers including Star Health, HDFC Ergo...
```

### Example 3: Availability Query Then Booking
```
Appointment: Hello! How can I assist you today?
User: When is Dr. Aneeta Rao available?
Appointment: [Calls query_doctor_availability(query="When is Dr. Aneeta Rao available?")]
Appointment: Dr. Aneeta Rao is available on Tuesday, Thursday, and Saturday from 10 AM to 1 PM. Would you like to book an appointment?
User: Yes, Thursday at 11 AM
Appointment: May I have your name, please?
User: Priya
[Continues with booking flow...]
```

## Testing Checklist

- [ ] Supervisor asks for name only once
- [ ] Supervisor recognizes returning callers
- [ ] Supervisor transfers without asking for confirmation
- [ ] Support calls support_rag for every question
- [ ] Support doesn't offer unnecessary transfers
- [ ] Appointment calls query_doctor_availability for availability questions
- [ ] Appointment collects info one question at a time
- [ ] Appointment confirms before booking
- [ ] Appointment provides clear confirmation with ID
- [ ] No agent asks the same question twice
- [ ] DateTime is in correct ISO 8601 format
- [ ] All required fields collected before booking

## Benefits

✅ **No Repeated Questions** - UserData + set_user_info prevents redundancy
✅ **Smooth Transfers** - No unnecessary confirmations
✅ **Complete Information** - Step-by-step collection with confirmation
✅ **Accurate Answers** - Always uses RAG for queries
✅ **Professional Flow** - Natural, conversational, one question at a time
✅ **Edge Case Handling** - Explicit instructions for all scenarios
✅ **Clear Examples** - Each prompt includes conversation examples
✅ **Maintainable** - Prompts in separate files, easy to update

## Next Steps

1. Test the agent with various scenarios
2. Monitor logs for any issues
3. Refine prompts based on real user interactions
4. Add more examples to prompts if needed
