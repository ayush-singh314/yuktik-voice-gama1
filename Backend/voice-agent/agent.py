# agent.py
import os
import asyncio
import logging
from dataclasses import dataclass, field
from typing import Optional, Dict, Any, List
from datetime import datetime, timedelta, time as dt_time
from dateutil import parser as dateutil_parser
import pytz
from dotenv import load_dotenv
import re


# LiveKit agents & utilities - adjust imports if your version differs
from livekit.agents import (
    Agent,
    AgentSession,
    JobContext,
    WorkerOptions,
    cli,
    RunContext,
    function_tool,
    RoomInputOptions,
)

# plugins
from livekit.plugins import noise_cancellation, silero, sarvam

# RAG & DB modules you already have in project
from rag import RAG          # <-- corrected import (uses the RAG class in rag.py)
from db import init_db, insert_appointment, cancel_appointment_by_id, get_appointment, list_appointments

# Load prompts
from propmts.supervisor_prompt import AGENT_INSTRUCTIONS as SUPERVISOR_INSTRUCTIONS
from propmts.support_prompt import AGENT_INSTRUCTIONS as SUPPORT_INSTRUCTIONS
from propmts.appointment_prompt import AGENT_INSTRUCTIONS as APPOINTMENT_INSTRUCTIONS

load_dotenv(".env.local")

logger = logging.getLogger("digitix_livekit_agents")
logger.setLevel(logging.INFO)

# Helper function to detect and transliterate Hindi text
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
    
    try:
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
    except Exception as e:
        logger.warning(f"Transliteration failed for '{text}': {e}. Using original.")
        return text

# TTS/STT Configuration
USE_SARVAM = True

def get_stt():
    """Get STT provider"""
    return sarvam.STT(language='hi-IN', model='saarika:v2.5')

def get_tts():
    """Get TTS provider"""
    return sarvam.TTS(target_language_code='hi-IN', speaker='anushka')

# ----------------------
# UserData & run-context
# ----------------------
@dataclass
class UserData:
    personas: Dict[str, Agent] = field(default_factory=dict)
    prev_agent: Optional[Agent] = None
    ctx: Optional[JobContext] = None
    user_name: Optional[str] = None
    user_phone: Optional[str] = None

    def summarize(self) -> str:
        summary = "User session for Digitix Clinic"
        if self.user_name:
            summary += f". Caller: {self.user_name}"
        return summary


RunContext_T = RunContext[UserData]


# ----------------------
# BaseAgent - common helpers
# ----------------------
class BaseAgent(Agent):
    async def on_enter(self) -> None:
        agent_name = self.__class__.__name__
        logger.info(f"[on_enter] Entering {agent_name}")
        userdata: UserData = self.session.userdata

        # annotate participant if room available
        try:
            if userdata.ctx and getattr(userdata.ctx, "room", None):
                await userdata.ctx.room.local_participants.set_attributes({"agent": agent_name})
        except Exception:
            logger.debug("Could not set participant attributes; continuing")

        # stitch previous agent's chat context (best-effort)
        if userdata.prev_agent:
            try:
                items_copy = self._truncate_chat_ctx(userdata.prev_agent.chat_ctx.items, keep_function_call=True)
                chat_ctx = self.chat_ctx.copy()
                existing_ids = {item.id for item in chat_ctx.items}
                items_copy = [item for item in items_copy if item.id not in existing_ids]
                chat_ctx.items.extend(items_copy)
                chat_ctx.add_message(role="system", content=f"You are {agent_name}. {userdata.summarize()}")
                await self.update_chat_ctx(chat_ctx)
                await self.session.generate_reply()
            except Exception:
                logger.debug("Context stitching failed (non-fatal)")

    def _truncate_chat_ctx(self, items: list, keep_last_n_messages: int = 6, keep_system_message: bool = False, keep_function_call: bool = False) -> list:
        def _valid_item(it):
            if not keep_system_message and getattr(it, "type", None) == "message" and getattr(it, "role", None) == "system":
                return False
            if not keep_function_call and getattr(it, "type", None) in ["function_call", "function_call_output"]:
                return False
            return True

        new_items = []
        for it in reversed(items):
            if _valid_item(it):
                new_items.append(it)
            if len(new_items) >= keep_last_n_messages:
                break
        new_items = list(reversed(new_items))
        while new_items and getattr(new_items[0], "type", None) in ["function_call", "function_call_output"]:
            new_items.pop(0)
        return new_items

    def _transfer_to_agent(self, name: str, context: RunContext_T) -> Optional[Agent]:
        userdata: UserData = context.userdata
        current_agent = getattr(context.session, "current_agent", None)
        next_agent = userdata.personas.get(name)
        userdata.prev_agent = current_agent
        return next_agent


# ----------------------
# Helper: inject context and generate using pipeline LLM
# ----------------------
async def inject_context_and_generate(agent: Agent, context: RunContext_T, question: str, docs: List[Dict[str, Any]], max_snippet_chars: int = 400) -> Dict[str, Any]:
    """
    Inject retrieved docs as a system context into the agent chat context, then call the pipeline LLM to generate the reply.
    Returns a dict with metadata about the generation and the docs used.

    agent: Agent instance (self)
    context: RunContext_T (unused currently but kept for parity)
    question: the user's question
    docs: list of dicts from rag.query -> each dict must have 'page_content' and 'metadata'
    """
    # Build compact, single-line snippets to avoid token bloat
    context_parts = []
    for i, d in enumerate(docs, start=1):
        page = (d.get("page_content") or "")[:max_snippet_chars].replace("\n", " ")
        meta = d.get("metadata") or {}
        source_label = meta.get("source") or meta.get("id") or d.get("id") or f"Source {i}"
        context_parts.append(f"[Source {i}] {source_label}\n{page}")

    context_block = "\n\n".join(context_parts)

    system_msg = (
        "You are Digitix Clinic's voice assistant. The user asked a question and I have retrieved relevant information from our database. "
        "Your job is to answer the user's question using ONLY the context provided below. "
        "Read the context carefully and provide a clear, direct answer. Be conversational and natural. "
        "DO NOT say you don't have information if the answer is in the context below.\n\n"
        "IMPORTANT FOR TTS CLARITY:\n"
        "- When mentioning addresses, spell out abbreviations (MG Road = M G Road, 4th Floor = Fourth Floor)\n"
        "- Break down complex addresses into smaller parts with pauses\n"
        "- For phone numbers, say digits in groups (91234 56789 = nine one two three four, five six seven eight nine)\n"
        "- Speak names clearly and slowly\n\n"
        f"RETRIEVED CONTEXT:\n{context_block}\n\n"
        f"USER'S QUESTION: {question}\n\n"
        "Now answer the user's question based on the context above. Be direct, helpful, and speak clearly for voice output."
    )

    # Log what we're sending to the LLM
    logger.info(f"inject_context_and_generate: Retrieved {len(docs)} docs for question: {question[:100]}")
    logger.debug(f"Context block length: {len(context_block)} chars")
    
    # Prepare a new chat context by copying current one and injecting system + user messages
    chat_ctx = agent.chat_ctx.copy()
    chat_ctx.add_message(role="system", content=system_msg)
    chat_ctx.add_message(role="user", content=question)

    # Update agent's chat context in session (use update_chat_ctx if available)
    try:
        await agent.update_chat_ctx(chat_ctx)
    except Exception as e:
        logger.warning(f"update_chat_ctx failed, using fallback: {e}")
        # fallback: assign directly if API differs
        agent.chat_ctx = chat_ctx

    # Trigger pipeline LLM generation (this will result in TTS spoken reply)
    await agent.session.generate_reply()

    return {"generated_by_pipeline": True, "docs": docs}


# ----------------------
# Supervisor Agent (Asha) - triage & routing
# ----------------------
class SupervisorAgent(BaseAgent):
    def __init__(self, rag: Optional[RAG] = None) -> None:
        # Asha - friendly Indian name
        super().__init__(
            instructions=SUPERVISOR_INSTRUCTIONS,
            # use configured STT/TTS
            stt=get_stt(),
            llm='gpt-4.1-mini',
            tts=get_tts(),
            vad=silero.VAD.load(),
        )
        self.rag = rag

    async def on_enter(self) -> None:
        await super().on_enter()
        # Let the LLM handle greeting based on the prompt instructions
        # The prompt knows to check if user_name exists and greet accordingly
        await self.session.generate_reply()

    @function_tool
    async def set_user_info(self, name: str, phone: Optional[str] = None, context: RunContext_T = None) -> Dict[str, Any]:
        """Store user's name and phone number for the session to avoid asking again."""
        userdata: UserData = context.userdata
        userdata.user_name = name
        if phone:
            userdata.user_phone = phone
        return {"ok": True, "name": name, "phone": phone}

    @function_tool
    async def transfer_to_appointment(self, context: RunContext_T) -> Optional[Agent]:
        """Transfer the caller to the appointment booking agent."""
        await self.session.say("Let me transfer you to our appointment booking agent.")
        return self._transfer_to_agent("appointment", context)

    @function_tool
    async def transfer_to_support(self, context: RunContext_T) -> Optional[Agent]:
        """Transfer the caller to the support agent for general questions."""
        await self.session.say("Let me transfer you to our support agent.")
        return self._transfer_to_agent("support", context)


# ----------------------
# SupportAgent - RAG-enabled (LangChain/Chroma)
# ----------------------
class SupportAgent(BaseAgent):
    def __init__(self, rag: RAG):
        super().__init__(
            instructions=SUPPORT_INSTRUCTIONS,
            stt=get_stt(),
            llm='gpt-4.1-mini',
            tts=get_tts(),
            vad=silero.VAD.load(),
        )
        self.rag = rag

    @function_tool
    async def support_rag(self, query: str, context: RunContext_T) -> Dict[str, Any]:
        """
        Retrieval-only RAG for SupportAgent:
         - fetch top docs via self.rag.query(query, k)
         - inject them into chat context and call the pipeline LLM to speak the answer
         - returns metadata about docs used
        """
        try:
            # DON'T say anything here - let the LLM handle the response
            # The prompt already instructs the LLM what to say
            
            # 1) Retrieve docs from the vectorstore (no LLM called here)
            docs = await self.rag.query(query, k=4)  # each doc: {"page_content":..., "metadata": {...}}
            if not docs:
                await self.session.say("I couldn't find specific information about that. Is there anything else I can help you with?")
                return {"generated_by_pipeline": False, "docs": [], "answer": None}

            # 2) Inject context and let the pipeline LLM generate the spoken answer
            res = await inject_context_and_generate(self, context, query, docs, max_snippet_chars=800)
            return res

        except Exception as e:
            logger.exception("support_rag failed")
            await self.session.say("I'm having trouble accessing that information right now. Let me try to help you another way.")
            return {"generated_by_pipeline": False, "docs": [], "error": str(e)}


    @function_tool
    async def transfer_to_supervisor(self, context: RunContext_T) -> Optional[Agent]:
        """Transfer the caller back to the supervisor agent. Only use if user explicitly requests."""
        await self.session.say("Let me transfer you back to our supervisor.")
        return self._transfer_to_agent("supervisor", context)


# ----------------------
# AppointmentAgent - DB-backed + RAG for doctor info
# ----------------------
class AppointmentAgent(BaseAgent):
    DEFAULT_TZ = pytz.timezone("Asia/Kolkata")

    def __init__(self, rag: Optional[RAG] = None, db_path: str = "appointments.db"):
        super().__init__(
            instructions=APPOINTMENT_INSTRUCTIONS,
            stt=get_stt(),
            llm='gpt-4.1-mini',
            tts=get_tts(),
            vad=silero.VAD.load(),
        )
        self.rag = rag
        self.db_path = db_path

    # -------------------------
    # Function tools
    # -------------------------

    @function_tool
    async def query_doctor_availability(
        self,
        query: str,
        context: RunContext_T = None
    ) -> Dict[str, Any]:
        """
        Query doctor availability and schedules. Call this whenever the user asks about:
        - When a doctor is available
        - Doctor schedules or timings
        - Available appointment slots
        - Which doctors are available on specific days
        
        Args:
            query: The user's question (e.g., "When is Dr. Sameer Kulkarni available?")
        
        Returns:
            Information about doctor availability from the database
        """
        logger.info(f"query_doctor_availability called with query: {query[:100]}")
        
        if not self.rag:
            logger.error("RAG not configured for AppointmentAgent!")
            await self.session.say("I don't have access to schedule information right now. Let me help you in another way.")
            return {"ok": False, "reason": "no_rag_configured"}

        try:
            # DON'T say anything here - let the LLM handle the response
            # The prompt already instructs the LLM what to say
            logger.info("Querying RAG for doctor availability...")
            
            # Query RAG for doctor schedule information
            # Note: We don't use metadata_filter because doctor names aren't in metadata
            # The RAG semantic search will find the right doctor based on the query
            docs = await self.rag.query(query, k=5, metadata_filter=None)
            logger.info(f"RAG returned {len(docs)} documents")
            
            if not docs:
                logger.warning("No documents found for availability query")
                await self.session.say("I couldn't find specific schedule information for that query. Could you tell me which doctor or specialty you're interested in?")
                return {"ok": False, "docs": []}
            
            # Inject context and let pipeline LLM generate spoken response
            logger.info("Injecting context and generating response...")
            gen = await inject_context_and_generate(self, context, query, docs, max_snippet_chars=600)
            logger.info("Successfully generated availability response")
            return {"ok": True, "generated": gen, "docs": docs}
            
        except Exception:
            logger.exception("query_doctor_availability failed")
            await self.session.say("I'm having trouble accessing schedule information. Let me try to help you in another way.")
            return {"ok": False, "reason": "internal_error"}

    @function_tool
    async def book_appointment(
        self,
        appointment_data: str,
        context: RunContext_T = None
    ) -> Dict[str, Any]:
        """
        Book an appointment by writing to the database.
        
        Args:
            appointment_data: JSON string with appointment details. Must include:
                - patient_name (str): Patient's full name
                - doctor (str): Doctor's full name (e.g., "Dr. Sameer Kulkarni")
                - datetime (str): Appointment date/time in ISO 8601 format (e.g., "2025-11-07T14:30:00+05:30")
                - phone (str, optional): Patient's phone number
                - notes (str, optional): Additional notes
        
        Example appointment_data:
        {
            "patient_name": "Rajesh Kumar",
            "doctor": "Dr. Sameer Kulkarni",
            "datetime": "2025-11-08T14:30:00+05:30",
            "phone": "+91-9876543210",
            "notes": "First consultation for chest pain"
        }
        
        Returns:
            Success: {"ok": True, "appointment_id": int, "details": {...}}
            Failure: {"ok": False, "reason": str}
        """
        import json
        
        try:
            # Parse the JSON data
            logger.info(f"book_appointment called with data: {appointment_data[:200]}...")
            data = json.loads(appointment_data)
            
            # Validate required fields
            required_fields = ["patient_name", "doctor", "datetime"]
            missing_fields = [f for f in required_fields if f not in data]
            if missing_fields:
                logger.warning(f"book_appointment called with missing fields: {missing_fields}. Data: {data}")
                # Don't say anything - let the LLM handle collecting missing info
                # The LLM should not have called this function without all data
                return {"ok": False, "reason": "missing_fields", "missing": missing_fields, "silent": True}
            
            patient_name = data["patient_name"]
            doctor = data["doctor"]
            datetime_iso = data["datetime"]
            phone = data.get("phone")
            notes = data.get("notes")
            
            # Transliterate Hindi names to English for database storage
            # This ensures TTS can pronounce names correctly when reading from DB
            if contains_hindi(patient_name):
                patient_name = await transliterate_to_english(patient_name)
                logger.info(f"Transliterated patient name to: {patient_name}")
            
            if contains_hindi(doctor):
                doctor = await transliterate_to_english(doctor)
                logger.info(f"Transliterated doctor name to: {doctor}")
            
            # Validate datetime format
            try:
                dt = dateutil_parser.isoparse(datetime_iso)
                if dt.tzinfo is None:
                    dt = self.DEFAULT_TZ.localize(dt)
                
                # Check if datetime is in the future
                now = datetime.now(self.DEFAULT_TZ)
                if dt < now:
                    await self.session.say("That time is in the past. Please provide a future date and time.")
                    return {"ok": False, "reason": "datetime_in_past"}
                    
            except Exception as e:
                logger.error(f"Invalid datetime format: {datetime_iso}, error: {e}")
                await self.session.say("I didn't quite catch that date and time. Could you tell me again when you'd like the appointment?")
                return {"ok": False, "reason": "invalid_datetime_format", "error": str(e)}
            
            # Insert into database
            logger.info(f"Booking appointment: {patient_name} with {doctor} at {datetime_iso}")
            try:
                appt_id = await insert_appointment(
                    self.db_path,
                    patient_name,
                    doctor,
                    datetime_iso,
                    phone,
                    notes
                )
                logger.info(f"Appointment booked successfully: ID={appt_id}")
            except Exception as db_error:
                logger.exception(f"Database error while booking appointment: {db_error}")
                await self.session.say("I'm having trouble saving the appointment right now. This seems to be a technical issue on our end. Let me try again.")
                return {"ok": False, "reason": "db_error", "error": str(db_error)}
            
            # Format confirmation message
            formatted_time = dt.strftime("%B %d, %Y at %I:%M %p")
            confirmation = (
                f"Appointment confirmed! Your appointment ID is {appt_id}. "
                f"{patient_name} is scheduled with {doctor} on {formatted_time}."
            )
            if phone:
                confirmation += f" We'll send a confirmation to {phone}."
            
            await self.session.say(confirmation)
            
            return {
                "ok": True,
                "appointment_id": appt_id,
                "details": {
                    "patient_name": patient_name,
                    "doctor": doctor,
                    "datetime": datetime_iso,
                    "phone": phone,
                    "notes": notes
                }
            }
            
        except json.JSONDecodeError as e:
            logger.exception(f"Invalid JSON in appointment_data: {appointment_data}")
            # Don't say anything - this is an LLM error, not user error
            return {"ok": False, "reason": "invalid_json", "error": str(e), "silent": True}
            
        except Exception as e:
            logger.exception(f"Unexpected error in book_appointment: {e}")
            await self.session.say("I'm having trouble with the booking system. Let me try to help you in another way.")
            return {"ok": False, "reason": "unexpected_error", "error": str(e)}

    @function_tool
    async def cancel_appointment(self, appointment_id: int, context: RunContext_T = None) -> Dict[str, Any]:
        try:
            ok = await cancel_appointment_by_id(self.db_path, appointment_id)
            if ok:
                await self.session.say(f"Appointment {appointment_id} has been cancelled.")
                return {"ok": True, "appointment_id": appointment_id}
            else:
                await self.session.say(f"Could not find appointment {appointment_id}. Please check the ID and try again.")
                return {"ok": False, "appointment_id": appointment_id, "reason": "not_found"}
        except Exception:
            logger.exception("cancel_appointment error")
            await self.session.say("I'm having trouble cancelling that appointment. There seems to be a technical issue.")
            return {"ok": False, "reason": "internal_error"}

    @function_tool
    async def list_patient_appointments(self, patient_name: Optional[str] = None, context: RunContext_T = None) -> Dict[str, Any]:
        """
        List existing appointments from the database.
        If patient_name is provided, filter by that patient.
        """
        try:
            appointments = await list_appointments(self.db_path, limit=50)
            
            if patient_name:
                # Filter by patient name (case-insensitive partial match)
                appointments = [
                    apt for apt in appointments 
                    if patient_name.lower() in apt.get("patient_name", "").lower()
                ]
            
            if not appointments:
                await self.session.say("I couldn't find any appointments." + (f" for {patient_name}" if patient_name else ""))
                return {"ok": True, "appointments": []}
            
            # Format response
            count = len(appointments)
            response = f"I found {count} appointment{'s' if count != 1 else ''}. "
            
            # Read out first few appointments
            for i, apt in enumerate(appointments[:3], 1):
                try:
                    dt = dateutil_parser.isoparse(apt["datetime"])
                    formatted = dt.strftime("%B %d at %I:%M %p")
                    response += f"Appointment {apt['id']}: {apt['patient_name']} with {apt['doctor']} on {formatted}. "
                except Exception:
                    pass
            
            if count > 3:
                response += f"And {count - 3} more."
            
            await self.session.say(response)
            return {"ok": True, "appointments": appointments}
            
        except Exception:
            logger.exception("list_patient_appointments failed")
            await self.session.say("Sorry, I couldn't retrieve appointments.")
            return {"ok": False, "reason": "internal_error"}

    @function_tool
    async def set_user_info(self, name: str, phone: Optional[str] = None, context: RunContext_T = None) -> Dict[str, Any]:
        """Store user's name and phone number for the session to avoid asking again."""
        userdata: UserData = context.userdata
        userdata.user_name = name
        if phone:
            userdata.user_phone = phone
        return {"ok": True, "name": name, "phone": phone}

    @function_tool
    async def transfer_to_supervisor(self, context: RunContext_T) -> Optional[Agent]:
        """Transfer the caller back to the supervisor agent. Only use if user explicitly requests or if you cannot help."""
        await self.session.say("Let me transfer you back to our supervisor.")
        return self._transfer_to_agent("supervisor", context)

    @function_tool
    async def transfer_to_support(self, context: RunContext_T) -> Optional[Agent]:
        """Transfer the caller to the support agent for general clinic questions. Only use if user explicitly requests."""
        await self.session.say("Let me transfer you to our support agent.")
        return self._transfer_to_agent("support", context)



# ----------------------
# Entrypoint - create rag, init db, agents, and start session
# ----------------------
async def entrypoint(ctx: JobContext):
    # init DB
    await init_db("appointments.db")

    # initialize separate RAG instances for different collections
    rag_support = RAG(
        persist_directory="./chroma_store",
        collection_name="support",
    )
    
    rag_appointments = RAG(
        persist_directory="./chroma_store",
        collection_name="appointments",
    )

    userdata = UserData(ctx=ctx)

    # instantiate agents with appropriate RAG instances
    supervisor = SupervisorAgent(rag=None)  # supervisor doesn't need RAG
    support = SupportAgent(rag=rag_support)
    appointment = AppointmentAgent(rag=rag_appointments, db_path="appointments.db")

    # register personas
    userdata.personas.update({
        "supervisor": supervisor,
        "support": support,
        "appointment": appointment,
    })

    # create session and start with supervisor Asha
    session = AgentSession[UserData](userdata=userdata)

    await session.start(
        agent=supervisor,
        room=ctx.room,
        room_input_options=RoomInputOptions(noise_cancellation=noise_cancellation.BVC()),
    )


# CLI runner
if __name__ == "__main__":
    cli.run_app(WorkerOptions(entrypoint_fnc=entrypoint))
