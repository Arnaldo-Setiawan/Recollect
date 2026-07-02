import sqlite3
import json
import re
import asyncio
import requests

# --- CONFIGURATION ---
OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL_NAME = "phi3:mini"

def get_cached_mood(name):
    """Check local database to see if we already analyzed this song."""
    try:
        with sqlite3.connect('recollect.db', timeout=5) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("SELECT v, e FROM echos WHERE song_name = ? LIMIT 1", (name,))
            return cursor.fetchone()
    except Exception as e:
        print(f"DB Cache Check Error: {e}")
        return None

def call_ollama(prompt):
    """Synchronous function to hit the local Ollama API."""
    payload = {
        "model": MODEL_NAME,
        "prompt": prompt,
        "stream": False,
        "format": "json",
        "options": {
            "temperature": 0.0  # FIX: Make the AI deterministic (no random guessing)
        }
    }
    response = requests.post(OLLAMA_URL, json=payload, timeout=45)
    response.raise_for_status()
    return response.json()['response']

async def calculate_coordinates(name: str, artist: str, genres: list, popularity: int, duration_ms: int):
    # STEP 1: DATABASE CHECK
    cached = get_cached_mood(name)
    if cached:
        print(f"--- DEBUG: '{name}' found in Memory (Database) ---")
        return {"v": cached['v'], "e": cached['e'], "method": "Local Database"}

    # STEP 2: LOCAL LLM GENERATION
    print(f"--- DEBUG: '{name}' is new. Asking {MODEL_NAME} ---")
    duration_min = round(duration_ms / 60000, 2)
    genre_str = ", ".join(genres) if genres else "Unknown"

    prompt = (
        f"Act as a music psychologist. Analyze the emotional profile of the song:\n"
        f"- Title: {name}\n"
        f"- Artist: {artist}\n"
        f"- Genres: {genre_str}\n"
        f"- Popularity Score: {popularity}/100\n"
        f"- Duration: {duration_min} minutes\n\n"
        "Return ONLY a JSON object with 'v' (valence/positivity 0.0-1.0) and 'e' (energy/intensity 0.0-1.0).\n"
        "Example format: {\"v\": 0.25, \"e\": 0.15}"
    )

    try:
        llm_response_text = await asyncio.to_thread(call_ollama, prompt)
        
        print(f"--- DEBUG: Raw LLM Output -> {llm_response_text} ---")
        
        match = re.search(r'\{.*\}', llm_response_text, re.DOTALL)
        if match:
            raw_data = json.loads(match.group())
            
            clean_data = {k.lower(): v for k, v in raw_data.items()}
            v_val = clean_data.get('v', clean_data.get('valence', 0.5))
            e_val = clean_data.get('e', clean_data.get('energy', 0.5))
            
            return {"v": float(v_val), "e": float(e_val), "method": f"Local LLM ({MODEL_NAME})"}
            
    except requests.exceptions.ConnectionError:
        print("!!! OLLAMA ERROR: Could not connect. Is Ollama running on your machine? !!!")
    except Exception as err:
        print(f"!!! MOOD ENGINE ERROR: {err}")
    
    # STEP 3: FALLBACK
    return {"v": 0.5, "e": 0.5, "method": "Emergency Fallback"}