# ContextCall AI

My final-year Data Science capstone at NOVA IMS.

An AI assistant that screens incoming phone calls. It reads what the caller says, looks up the answer in your own documents, and decides whether to block the call, handle it for you, or ask you to pick up.

## What it does
- **Function calling:** the model picks one of four tools: `SearchKnowledgeBase`, `HandleAutonomously`, `EscalateToHuman`, `BlockSpam`
- **Agent loop:** when it needs information, it searches the knowledge base, gets the results back, and decides again (max 5 turns)
- **Knowledge base (RAG):** every `.txt` or `.pdf` file in `data/` is split into small chunks (about 300 characters, each tagged with its document title) and embedded with Gemini embeddings. Search ranks chunks by cosine similarity and returns the top 3, so it matches by meaning and points at the exact part of a document
- **Call notes:** after each call, `SaveCallInformation` extracts the caller, a summary and action items
- **Web app:** Streamlit app with a live call view, a call log with action items, the knowledge base in the sidebar and `.txt` / `.pdf` upload

## How it works
```
caller transcript
      |
  Gemini 2.5 Flash (function calling)
      |-- SearchKnowledgeBase --> embed query --> cosine similarity over chunks --> top 3 back to the model
      |-- HandleAutonomously  (answer the caller)
      |-- EscalateToHuman     (summary for you)
      |-- BlockSpam
  loop until a final action (max 5 turns)
```

## How to run
1. Install the packages:
   ```
   pip install -r requirements.txt
   ```
2. Set your Gemini API key:
   ```
   export GEMINI_API_KEY="your-key-here"
   ```
3. Start the app:
   ```
   python -m streamlit run app.py
   ```
4. Run the test set (10 calls with expected answers, prints a score):
   ```
   python main_test.py
   ```

## Project structure
- `tools.py`: the pipeline: tool definitions, agent loop, embeddings and semantic search, post-call notes
- `app.py`: the Streamlit app
- `main_test.py`: 10 simulated calls with expected tools and a score (currently 9/10)
- `data/`: the knowledge base documents
- `.streamlit/config.toml`: the app theme

## Roadmap
1. ~~Agent loop~~ done
2. ~~Knowledge base with semantic search~~ done
3. Evals: more test calls, repeated runs per call
4. Robustness: uploads that persist, OCR for scanned PDFs, tracing
5. Calendar and email tools, so more calls can be handled without the user
6. Audio: transcribe real calls instead of pasting transcripts
