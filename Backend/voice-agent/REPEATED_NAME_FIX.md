# Repeated Name Question Fix ✅

## Problem
When user was transferred from Supervisor to Appointment Agent:
```
Supervisor: "Hello Priyanshu, let me transfer you to appointment booking."
[Transfer]
Appointment: "Hello Priyanshu! How can I help you?"
Appointment: "May I have your name, please?" ❌ WRONG!
```

The agent greeted by name but then asked for the name again - very confusing!

## Root Cause

The AppointmentAgent prompt had a rigid flow that always asked for name in Step 3:

```
3. *Information Collection*
   **Patient Name:**
   - [3.1 if name not known] → **Q**: "May I have your name, please?"
   - [3.2 if R = name given] → Store using `set_user_info(name=<name>)`.
```

The LLM was following this step-by-step flow without checking if the name was already known from the supervisor transfer.

## Solution Applied

### 1. Updated Greeting Logic (Lines 44-47)
```
1. *Greeting*
   - [1.0 if caller_name is already known] → **Q**: "Hello <name>! I'm here to help you book an appointment. How can I assist you today?"
   - [1.1 if caller_name is NOT known] → **Q**: "Hello! I'm here to help you book an appointment. May I have your name first?"
     - [1.1.1 if R = name given] → Store using `set_user_info(name=<name>)`. Then say: "Thank you, <name>. How can I assist you today?"
```

### 2. Updated Information Collection (Lines 57-60)
```
**Patient Name:**
- [3.1 if name already known from UserData] → Skip this step, use the stored name.
- [3.2 if name not known] → **Q**: "May I have your name, please?"
- [3.3 if R = name given] → Store using `set_user_info(name=<name>)`.
```

### 3. Added Explicit Guideline (Line 103)
```
- **CHECK IF NAME IS KNOWN**: Before asking for name, check if you already know it. If you greeted them by name, DON'T ask for it again!
```

### 4. Updated Examples

**Example 2: Returning Caller (Name Already Known)**
```
**Q:** Hello Priyanshu! I'm here to help you book an appointment. How can I assist you today?
**R:** I want to book an appointment.
**Q:** Which doctor would you like to see?  ← Goes straight to doctor, NOT asking for name!
**R:** Dr. Sameer Kulkarni
...
```

## How It Works Now

### Scenario 1: Transferred from Supervisor (Name Known)
```
Supervisor: Stores name "Priyanshu" in UserData
[Transfer to Appointment]
Appointment: Checks UserData → name exists
Appointment: "Hello Priyanshu! I'm here to help you book an appointment. How can I assist you today?"
User: "I want to book an appointment"
Appointment: "Which doctor would you like to see?" ← Skips name collection!
```

### Scenario 2: Direct Call to Appointment (Name Unknown)
```
Appointment: Checks UserData → name doesn't exist
Appointment: "Hello! I'm here to help you book an appointment. May I have your name first?"
User: "Rajesh Kumar"
Appointment: Stores name with set_user_info()
Appointment: "Thank you, Rajesh. How can I assist you today?"
```

## Files Modified

1. ✅ **propmts/appointment_prompt.py**
   - Lines 44-47: Updated greeting logic to check if name is known
   - Lines 57-60: Updated information collection to skip name if known
   - Line 103: Added explicit guideline
   - Lines 151-164: Added Example 2 showing proper flow with known name
   - Lines 168-183: Fixed Example 3 to not ask for name twice

## Benefits

✅ **No Repeated Questions** - Name asked only once
✅ **Smooth Transfers** - Appointment agent recognizes transferred users
✅ **Better UX** - No confusion or frustration
✅ **Consistent with Supervisor** - Both agents check UserData
✅ **Clear Examples** - Shows both scenarios (known/unknown name)

## Testing Checklist

- [ ] Supervisor collects name → Transfer to Appointment → Appointment doesn't ask for name
- [ ] Direct call to Appointment → Appointment asks for name once
- [ ] Appointment greets by name if known
- [ ] Name is used in booking confirmation
- [ ] Works in both Hindi and English

## Key Insight

The LLM needs **explicit conditional logic** in the prompt:
- ❌ "Collect name" → Always asks
- ✅ "If name not known, collect name" → Checks first

The prompt must mirror the code's UserData logic so the LLM can make intelligent decisions based on context.
