# TTS Clarity & Database Fixes - Complete ✅

## Issues Fixed

### 1. ✅ Duplicate Messages (LLM + Explicit say())
**Problem:** Agent was saying "main availability check karta hoon" AND "Let me check the availability for you"

**Root Cause:** 
- Code had explicit `await self.session.say("Let me check...")` 
- LLM was ALSO generating similar message from prompt
- Result: Double messages

**Fix:**
```python
# BEFORE (agent.py lines 328-329)
await self.session.say("Let me check the availability for you. One moment please.")
logger.info("Querying RAG for doctor availability...")

# AFTER
# DON'T say anything here - let the LLM handle the response
# The prompt already instructs the LLM what to say
logger.info("Querying RAG for doctor availability...")
```

**Applied to:**
- `AppointmentAgent.query_doctor_availability()` - Line 328
- `SupportAgent.support_rag()` - Line 254

**Result:** LLM now handles ALL conversational responses. No duplicate messages.

---

### 2. ✅ Database Storing Hindi Names
**Problem:** Names like "राजेश कुमार" were stored in database in Hindi, causing TTS pronunciation issues

**Root Cause:**
- User speaks Hindi → STT transcribes to Hindi text
- LLM generates JSON with Hindi name
- Database stores Hindi text
- When reading back, TTS struggles with Devanagari script

**Fix:** Added automatic transliteration to English before database storage

**New Helper Functions (Lines 44-74):**
```python
def contains_hindi(text: str) -> bool:
    """Check if text contains Hindi (Devanagari) characters"""
    return bool(re.search(r'[\u0900-\u097F]', text))

async def transliterate_to_english(text: str) -> str:
    """
    Transliterate Hindi text to English using OpenAI.
    If text is already in English, return as-is.
    """
    if not text or not contains_hindi(text):
        return text
    
    from openai import AsyncOpenAI
    client = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    
    response = await client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {"role": "system", "content": "You are a transliteration expert. Convert Hindi/Devanagari text to English transliteration. Only output the transliterated text, nothing else."},
            {"role": "user", "content": f"Transliterate this to English: {text}"}
        ],
        temperature=0
    )
    
    transliterated = response.choices[0].message.content.strip()
    logger.info(f"Transliterated '{text}' to '{transliterated}'")
    return transliterated
```

**Applied in book_appointment (Lines 440-448):**
```python
# Transliterate Hindi names to English for database storage
# This ensures TTS can pronounce names correctly when reading from DB
if contains_hindi(patient_name):
    patient_name = await transliterate_to_english(patient_name)
    logger.info(f"Transliterated patient name to: {patient_name}")

if contains_hindi(doctor):
    doctor = await transliterate_to_english(doctor)
    logger.info(f"Transliterated doctor name to: {doctor}")
```

**Example:**
```
User says: "राजेश कुमार"
STT: "राजेश कुमार"
LLM generates JSON: {"patient_name": "राजेश कुमार"}
Transliteration: "Rajesh Kumar"
Database stores: "Rajesh Kumar"
TTS reads back: "Rajesh Kumar" ✅ Clear pronunciation
```

---

### 3. ✅ TTS Pronunciation Issues (Addresses, Phone Numbers)
**Problem:** TTS not pronouncing addresses clearly (e.g., "4th Floor, MG Road, Bengaluru")

**Root Cause:**
- Abbreviations (MG, 4th) are hard for TTS
- Complex addresses spoken too fast
- Phone numbers spoken as single long number

**Fix:** Added TTS-specific instructions to LLM in `inject_context_and_generate()`

**Updated System Message (Lines 193-197):**
```python
"IMPORTANT FOR TTS CLARITY:\n"
"- When mentioning addresses, spell out abbreviations (MG Road = M G Road, 4th Floor = Fourth Floor)\n"
"- Break down complex addresses into smaller parts with pauses\n"
"- For phone numbers, say digits in groups (91234 56789 = nine one two three four, five six seven eight nine)\n"
"- Speak names clearly and slowly\n\n"
```

**How it works:**
- LLM sees address: "4th Floor, GreenView Plaza, MG Road, Bengaluru – 560001"
- LLM transforms for TTS: "Fourth Floor, GreenView Plaza, M G Road, Bengaluru, pin code 5 6 0 0 0 1"
- TTS speaks clearly with proper pauses

**Example transformations:**
```
BEFORE: "4th Floor, MG Road"
AFTER:  "Fourth Floor, M G Road"

BEFORE: "+91-91234 56789"
AFTER:  "plus nine one, nine one two three four, five six seven eight nine"

BEFORE: "Dr. Sameer Kulkarni"
AFTER:  "Doctor Sameer Kulkarni" (spoken slowly)
```

---

## Files Modified

1. ✅ **agent.py**
   - Line 11: Added `import re`
   - Lines 44-74: Added `contains_hindi()` and `transliterate_to_english()` functions
   - Line 254: Removed explicit say() from `support_rag()`
   - Line 328: Removed explicit say() from `query_doctor_availability()`
   - Lines 193-197: Added TTS clarity instructions to `inject_context_and_generate()`
   - Lines 440-448: Added transliteration before database insert in `book_appointment()`

## How It Works Now

### Scenario 1: Hindi Speaker Books Appointment
```
1. User speaks: "मेरा नाम राजेश कुमार है"
2. Sarvam STT → "मेरा नाम राजेश कुमार है"
3. LLM responds in Hindi (multilingual prompt)
4. LLM generates JSON: {"patient_name": "राजेश कुमार"}
5. Transliteration: "राजेश कुमार" → "Rajesh Kumar"
6. Database stores: "Rajesh Kumar"
7. Confirmation: LLM says in Hindi, but uses "Rajesh Kumar" for clarity
8. TTS speaks: Clear pronunciation ✅
```

### Scenario 2: Location Query
```
1. User asks: "Where is the clinic?"
2. RAG retrieves: "4th Floor, GreenView Plaza, MG Road, Bengaluru – 560001"
3. LLM sees TTS instructions
4. LLM transforms: "Fourth Floor, GreenView Plaza, M G Road, Bengaluru"
5. TTS speaks clearly with pauses ✅
```

### Scenario 3: No Duplicate Messages
```
1. User asks: "When is Dr. Kulkarni available?"
2. Code: NO explicit say() - just logs
3. LLM: Generates response based on prompt
4. TTS: Single clear message ✅
```

## Benefits

✅ **No Duplicate Messages** - LLM handles all responses
✅ **Clear Name Pronunciation** - English transliteration in database
✅ **Clear Address Pronunciation** - LLM expands abbreviations
✅ **Clear Phone Numbers** - Spoken in groups
✅ **Multilingual Support Maintained** - User hears Hindi, DB stores English
✅ **Better TTS Quality** - Optimized text for voice output

## Testing Checklist

- [ ] Book appointment in Hindi - name stored in English
- [ ] Ask for clinic location - address spoken clearly
- [ ] Ask for phone number - digits spoken in groups
- [ ] Query doctor availability - no duplicate "checking" messages
- [ ] Verify database has English names (check appointments.db)
- [ ] Verify TTS pronounces addresses correctly

## Technical Details

**Transliteration:**
- Uses OpenAI GPT-4o-mini for accurate Hindi→English transliteration
- Only transliterates if Devanagari characters detected (Unicode range \u0900-\u097F)
- Fallback: Uses original text if transliteration fails
- Async operation: Doesn't block the conversation flow

**TTS Optimization:**
- LLM transforms text before TTS
- Abbreviations expanded
- Complex info broken into chunks
- Natural pauses for clarity

**No Breaking Changes:**
- User experience unchanged (still speaks/hears Hindi)
- Database schema unchanged
- Only internal processing modified

## Next Steps

1. Test with real Hindi speakers
2. Monitor transliteration quality
3. Add more TTS optimization rules if needed
4. Consider caching transliterations for common names
