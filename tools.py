import io
import os
from google import genai
from google.genai import types
from pydantic import BaseModel, Field
from typing import Literal
import numpy as np
from pypdf import PdfReader

# --- 1. Agent Tool Definitions (Pydantic Schemas) ---

class SearchKnowledgeBase(BaseModel):
    '''Use this when the caller asks for specific information (invoices, accounts, business hours). Always search before answering. Never make up facts'''
    query:str = Field(description="Specific word that you pick from the request that can be matched to the one in the database when you're looking for it.")


class EscalateToHuman(BaseModel):
    """Use this tool when the call is of high importance or requires the user's direct attention (e.g., emergencies, important clients)."""
    summary_for_user: str = Field(description="A brief summary shown on the user's dashboard explaining why they need to take this call.")
    priority: Literal["low", "medium", "high"] = Field(description="Urgency of the escalation.")

class BlockSpam(BaseModel):
    """Use this tool to immediately hang up and block the caller if they are a telemarketer, scammer, or robocall."""
    spam_category: str = Field(description="Category of spam (e.g., 'telemarketer', 'robocall', 'scam').")
    confidence: float = Field(description="Confidence score from 0.0 to 1.0 that this is spam.")

class HandleAutonomously(BaseModel):
    """Use this tool to handle the caller's request directly without bothering the user, using retrieved knowledge or standard pleasantries."""
    message_to_caller: str = Field(description="The exact text to synthesize into speech to respond to the caller.")
    action_taken: str = Field(description="Internal note of what action the AI took.")

class SaveCallInformation(BaseModel):
    """Parse the full transcript at the end of the call and save the extracted information to the database."""
    caller_identifier: str = Field(description="Name, company, or phone number of the caller.")
    call_summary: str = Field(description="A concise summary of the entire call.")
    action_items: list[str] = Field(description="List of actionable tasks resulting from the call.")
    entities: list[str] = Field(description="Key entities like dates, accounts, invoices, etc.")

# --- 2. Pipeline Execution Logic ---
def as_tool(model):
    """Translate a Pydantic form into a format Gemini understands."""
    return types.FunctionDeclaration(
        name=model.__name__,
        description=model.__doc__,
        parameters_json_schema=model.model_json_schema(),
    )
def cosine_similarity(a,b):
    dot_product = np.dot(a,b)
    score = dot_product/(np.linalg.norm(a) * np.linalg.norm(b))
    return score


def extract_text(filename, raw_bytes):
    """Turns an uploaded or stored file into plain text. Supports .txt and .pdf."""
    if filename.lower().endswith(".pdf"):
        reader = PdfReader(io.BytesIO(raw_bytes))
        pages = [page.extract_text() or "" for page in reader.pages]
        return "\n\n".join(pages)
    return raw_bytes.decode("utf-8", errors="replace")


def split_into_chunks(text, max_chars=300):
    """Splits a document into small pieces so search can point at the exact part that answers a question.

    Lines are grouped together until a chunk reaches about max_chars.
    The document's first line (usually its title) is added to every chunk,
    so each chunk still says what document it came from.
    """
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        return []
    title = lines[0]
    body = lines[1:] or lines

    chunks = []
    current = ""
    for line in body:
        if current and len(current) + len(line) > max_chars:
            chunks.append(current)
            current = ""
        current = f"{current}\n{line}" if current else line
    if current:
        chunks.append(current)

    return [f"{title}\n{chunk}" if chunk != title else chunk for chunk in chunks]

class ContextCallPipeline:
    def __init__(self):
        # Initialize the GenAI client (requires GEMINI_API_KEY environment variable)
        api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        self.client = genai.Client(api_key=api_key)
        self.model_name = "gemini-2.5-flash" # Flash is best for fast, live function calling
        self.system_prompt = (
            "You are ContextCall AI, an intelligent personal assistant managing incoming communications. "
            "You are currently intercepting a live call. Analyze the transcript and decide the best course of action. "
            "You can escalate to the human for important matters, block spam/telemarketers, or handle routine requests autonomously. "
            "Never promise actions you cannot take yourself, such as sending emails or booking meetings."
        )

        # Knowledge base: every .txt or .pdf file in data/ is loaded, split into chunks and embedded once
        self.mock_database = {}   # filename -> full text (shown in the app)
        self.chunks = []          # one entry per chunk: {"file", "text", "embedding"}
        for filename in sorted(os.listdir("data")):
            with open(f'data/{filename}', "rb") as f:
                text = extract_text(filename, f.read())
            if text.strip():
                self.add_document(filename, text)

    def add_document(self, filename, text):
        """Stores a document, splits it into chunks and embeds every chunk."""
        self.mock_database[filename] = text
        pieces = split_into_chunks(text)
        # One API call per document: Gemini embeds a list of texts in one go
        result = self.client.models.embed_content(model="gemini-embedding-001", contents=pieces)
        for piece, embedding in zip(pieces, result.embeddings):
            self.chunks.append({"file": filename, "text": piece, "embedding": embedding.values})
    def search_kb(self, query):
        matches = []
        for i in self.mock_database:
            for j in query.split():
                if j.lower() in self.mock_database[i].lower() and self.mock_database[i] not in matches:
                    matches.append(self.mock_database[i])
        return matches
    def semantic_search(self, query, top_k=3):
        """Returns the top_k chunks closest in meaning to the query, as (filename, chunk text) pairs."""
        result = self.client.models.embed_content(model="gemini-embedding-001", contents=query)
        query_embedding = result.embeddings[0].values

        scored = []
        for chunk in self.chunks:
            scored.append((cosine_similarity(query_embedding, chunk["embedding"]), chunk["file"], chunk["text"]))

        scored.sort(key=lambda item: item[0], reverse=True)
        best_chunks = []
        for score, filename, text in scored[0:top_k]:
            best_chunks.append((filename, text))
        return best_chunks

    def process_live_call(self, transcript: str):
        """Workflow 1: Triage the call and decide whether to block, handle, or escalate."""
        prompt = (
            f"Here is the caller's transcript:\n'{transcript}'\n\n"
            "Choose the most appropriate tool to respond."
        )
        conversation = [prompt]
        steps = []

        try:

            for x in range(5):
                
                
                response = self.client.models.generate_content(
                    model=self.model_name,
                    contents=conversation,
                    config=types.GenerateContentConfig(
                        system_instruction=self.system_prompt,
                        # Provide the 3 Triage Tools
                        tools=[types.Tool(function_declarations=[as_tool(EscalateToHuman), as_tool(BlockSpam), as_tool(HandleAutonomously),as_tool(SearchKnowledgeBase)])],
                        temperature=0.0, # Deterministic decision making
                    )
                )

                # Check if the model called a function
                if response.function_calls:
                    call = response.function_calls[0]
                    if call.name == "SearchKnowledgeBase":
                        query = call.args["query"]
                        steps.append(f"🔎 Searched: {query}")
                        results = self.semantic_search(query)
                        for filename in dict.fromkeys(name for name, text in results):
                            steps.append(f"📄 Found: {filename}")
                        conversation.append(response.candidates[0].content)
                        conversation.append(types.Part.from_function_response(name=call.name, response={"results": results}))
                        continue
                    return {"tool_called": call.name, "arguments": call.args, "steps": steps}
                else:
                    return {"error": "Model did not trigger a tool.", "raw_response": response.text}
            return {"error": "Too many tries", "steps": steps}
        except Exception as e:

            return {"error": str(e)}

    def process_post_call(self, full_transcript: str):
        """Workflow 2: Extract information and save state after the call ends."""
        prompt = f"The call has ended. Here is the full transcript:\n'{full_transcript}'\nPlease extract and save the information."
        
        try:
            response = self.client.models.generate_content(
                model=self.model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    tools=[types.Tool(function_declarations=[as_tool(SaveCallInformation)])],
                    # Force the model to use the save tool
                    tool_config=types.ToolConfig(
                        function_calling_config=types.FunctionCallingConfig(
                            mode="ANY" 
                        )
                    ),
                    temperature=0.0
                )
            )

            if response.function_calls:
                call = response.function_calls[0]
                return {"tool_called": call.name, "arguments": call.args}
            return {"error": "Model did not save the call."}

        except Exception as e:
            return {"error": str(e)}