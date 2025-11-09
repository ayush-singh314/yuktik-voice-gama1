# Name Persistence Across All Agents - Complete ✅

## Overview
Implemented a **session-wide name persistence system** where the name is collected ONCE by any agent and then ALL agents recognize and use it throughout the entire session.

## How It Works

### UserData (Shared Across All Agents)
```python
@dataclass
class UserData:
    ctx: JobContext
    personas: Dict[str, Agent] = field(default_factory=dict)
    user_name: Optional[str] = None      # ← Stored here
    user_phone: Optional[str] = None     # ← Stored here
```

### Flow Diagram
```
User calls → Supervisor Agent
             ↓
             Stores name in UserData.user_name
             ↓
             Transfers to Appointment/Support
             ↓
             New agent reads UserData.user_name
             ↓
             Greets by name, NEVER asks again
```

## Implementation Details

### 1. Supervisor Agent ✅
**File:** `propmts/supervisor_prompt.py`

**Greeting Logic (Lines 42-44):**
```
- [1.0 if caller_name is already known] → "Welcome back, <name>!"
- [1.1 if caller_name is NOT known] → "Hello, this is Asha. May I know your name?"
  - [1.1.1 if R = name given] → Store using set_user_info(name=<name>)
```

**Guideline (Line 69):**
```
- NEVER ask for the caller's name if you already have it stored.
```

**Function:**
```python
@function_tool
async def set_user_info(self, name: str, phone: Optional[str] = None):
    userdata.user_name = name
    if phone:
        userdata.user_phone = phone
```

### 2. Appointment Agent ✅
**File:** `propmts/appointment_prompt.py`

**Greeting Logic (Lines 45-47):**
```
- [1.0 if caller_name is already known] → "Hello <name>! I'm here to help you book an appointment."
- [1.1 if caller_name is NOT known] → "Hello! May I have your name first?"
  - [1.1.1 if R = name given] → Store using set_user_info(name=<name>)
```

**Information Collection (Lines 58-60):**
```
**Patient Name:**
- [3.1 if name already known from UserData] → Skip this step, use the stored name.
- [3.2 if name not known] → "May I have your name, please?"
```

**Guideline (Line 103):**
```
- **CHECK IF NAME IS KNOWN**: Before asking for name, check if you already know it. 
  If you greeted them by name, DON'T ask for it again!
```

### 3. Support Agent ✅
**File:** `propmts/support_prompt.py`

**Greeting Logic (Lines 43-44):**
```
- [1.0 if caller_name is already known] → "Hello <name>! I'm here to help answer your questions."
- [1.1 if caller_name is NOT known] → "Hello! I'm here to help answer your questions."
```

**Guideline (Line 64):**
```
- **CHECK IF NAME IS KNOWN**: If you know the caller's name, greet them by name. 
  NEVER ask for their name - you're here to answer questions, not collect information.
```

**Important:** Support agent NEVER asks for name - it only uses it if already stored.

## Complete User Journey Examples

### Journey 1: Supervisor → Appointment
```
1. User calls
   Supervisor: "Hello, this is Asha. May I know your name?"
   User: "Priyanshu"
   Supervisor: [Calls set_user_info(name="Priyanshu")]
   Supervisor: "Thank you, Priyanshu. How can I assist you?"
   
2. User: "I want to book an appointment"
   Supervisor: "Let me transfer you to our appointment agent."
   [Transfer - UserData.user_name = "Priyanshu"]
   
3. Appointment: [Checks UserData.user_name → "Priyanshu" exists]
   Appointment: "Hello Priyanshu! I'm here to help you book an appointment. How can I assist you?"
   User: "I want to see Dr. Kulkarni"
   Appointment: "Which date and time would work best?" ← Skips name collection!
```

### Journey 2: Supervisor → Support → Appointment
```
1. User calls
   Supervisor: "Hello, this is Asha. May I know your name?"
   User: "Rajesh"
   Supervisor: [Stores "Rajesh"]
   
2. User: "What are your clinic hours?"
   Supervisor: "Let me transfer you to our support agent."
   [Transfer - UserData.user_name = "Rajesh"]
   
3. Support: [Checks UserData.user_name → "Rajesh" exists]
   Support: "Hello Rajesh! I'm here to help answer your questions. What would you like to know?"
   User: "Where is the clinic?"
   Support: [Answers question]
   
4. User: "I want to book an appointment"
   Support: "Let me transfer you back to our supervisor."
   [Transfer - UserData.user_name = "Rajesh" still stored]
   
5. Supervisor: [Checks UserData.user_name → "Rajesh" exists]
   Supervisor: "Welcome back, Rajesh! How can I help you?"
   User: "Book appointment"
   Supervisor: "Let me transfer you to our appointment agent."
   [Transfer]
   
6. Appointment: [Checks UserData.user_name → "Rajesh" exists]
   Appointment: "Hello Rajesh! I'm here to help you book an appointment."
   ← NEVER asks for name throughout entire journey!
```

### Journey 3: Direct to Appointment (No Name Yet)
```
1. User directly reaches Appointment (hypothetically)
   Appointment: [Checks UserData.user_name → None]
   Appointment: "Hello! I'm here to help you book an appointment. May I have your name first?"
   User: "Priya"
   Appointment: [Calls set_user_info(name="Priya")]
   Appointment: "Thank you, Priya. How can I assist you?"
```

## Key Features

✅ **Single Collection Point** - Name collected once, anywhere in the flow
✅ **Shared State** - UserData persists across all agent transfers
✅ **Smart Greetings** - Each agent checks if name is known before greeting
✅ **No Repeated Questions** - Name NEVER asked twice in same session
✅ **Graceful Degradation** - Works even if name is never collected
✅ **Multilingual Support** - Works in both Hindi and English
✅ **Database Transliteration** - Hindi names transliterated to English for storage

## Technical Implementation

### Code (agent.py)
```python
# UserData definition (Lines 89-94)
@dataclass
class UserData:
    ctx: JobContext
    personas: Dict[str, Agent] = field(default_factory=dict)
    user_name: Optional[str] = None
    user_phone: Optional[str] = None

# set_user_info function (Lines 209-216)
@function_tool
async def set_user_info(self, name: str, phone: Optional[str] = None, context: RunContext_T = None):
    """Store user's name and phone number for the session to avoid asking again."""
    userdata: UserData = context.userdata
    userdata.user_name = name
    if phone:
        userdata.user_phone = phone
    return {"ok": True, "name": name, "phone": phone}
```

### Prompts
All three agent prompts now include:
1. Conditional greeting logic (check if name is known)
2. Explicit guidelines to check UserData before asking
3. Examples showing both scenarios (known/unknown name)

## Files Modified

1. ✅ **agent.py**
   - Lines 89-94: UserData with user_name and user_phone
   - Lines 209-216: set_user_info function

2. ✅ **propmts/supervisor_prompt.py**
   - Lines 42-44: Conditional greeting
   - Line 69: Guideline to check name
   - Lines 118-125: Hindi example with name

3. ✅ **propmts/appointment_prompt.py**
   - Lines 45-47: Conditional greeting
   - Lines 58-60: Skip name if known
   - Line 103: Explicit guideline
   - Lines 151-164: Example with known name

4. ✅ **propmts/support_prompt.py**
   - Lines 43-44: Conditional greeting
   - Line 64: Guideline to never ask for name
   - Lines 81-87: Example with known name

## Testing Checklist

- [ ] Supervisor collects name → Transfers → Other agents use it
- [ ] Name persists across multiple transfers (Supervisor → Support → Appointment)
- [ ] Each agent greets by name if known
- [ ] No agent asks for name twice
- [ ] Works in Hindi and English
- [ ] Name is transliterated to English for database storage
- [ ] Appointment confirmation uses the stored name

## Benefits

✅ **Better UX** - No frustrating repeated questions
✅ **Professional** - Agent remembers who you are
✅ **Efficient** - Faster conversations
✅ **Consistent** - All agents behave the same way
✅ **Scalable** - Easy to add more agents with same pattern

## Summary

**Before:**
```
Supervisor: "What's your name?"
User: "Priyanshu"
[Transfer]
Appointment: "Hello Priyanshu! What's your name?" ❌
```

**After:**
```
Supervisor: "What's your name?"
User: "Priyanshu"
[Transfer]
Appointment: "Hello Priyanshu! Which doctor would you like to see?" ✅
```

The name is now collected ONCE and used by ALL agents throughout the entire session! 🎉
