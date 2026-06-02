"""
LLM Router: Unified interface for local Ollama and remote Ollama.
Supports streaming responses.
"""

import asyncio
import json
import os
import time
from typing import AsyncGenerator, Optional

import aiohttp
from dotenv import load_dotenv

load_dotenv()

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
OLLAMA_REMOTE_URL = os.getenv("OLLAMA_REMOTE_URL", "")
DEFAULT_MODEL = os.getenv("DEFAULT_CHAT_MODEL", "qwen3.5:9b")


class LLMRouter:
    def __init__(self):
        self._session: Optional[aiohttp.ClientSession] = None
        self._cache = None
        self._cache_time = 0
        self._cache_ttl = 5  # seconds

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession()
        return self._session

    async def close(self):
        if self._session and not self._session.closed:
            await self._session.close()

    def resolve_model(self, model_string: str) -> tuple[str, str]:
        """Resolves model string to backend and name."""
        model_string = model_string or DEFAULT_MODEL

        if model_string.startswith("remote/"):
            return "ollama_remote", model_string.replace("remote/", "")
        else:
            return "ollama_local", model_string

    async def fetch_ollama_models(self, url: str, provider: str) -> list[dict]:
        """Internal helper to fetch models from a specific Ollama instance."""
        try:
            session = await self._get_session()
            async with session.get(f"{url}/api/tags", timeout=2) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return [
                        {
                            "id": f"{'remote/' if provider == 'remote' else ''}{m['name']}",
                            "name": f"{m['name']}{' (Remote)' if provider == 'remote' else ''}",
                            "provider": provider
                        }
                        for m in data.get("models", [])
                    ]
        except Exception:
            pass
        return []

    async def get_available_models(self) -> dict:
        """Fetches available models from Ollama with caching and parallelism."""
        now = time.time()
        if self._cache and (now - self._cache_time) < self._cache_ttl:
            return self._cache

        tasks = [self.fetch_ollama_models(OLLAMA_URL, "local")]
        if OLLAMA_REMOTE_URL:
            tasks.append(self.fetch_ollama_models(OLLAMA_REMOTE_URL, "remote"))
        
        results = await asyncio.gather(*tasks)
        
        models = []
        for res in results:
            models.extend(res)
            
        ollama_running = any(m["provider"] == "local" for m in models)
        
        # Add Cloud Models if local Ollama is running or as a fixed set
        cloud_model_ids = [
            "gemma4:31b-cloud",
            "gemma3:12b-cloud",
            "gpt-oss:20b-cloud",
            "gpt-oss:120b-cloud",
        ]
        
        for cid in cloud_model_ids:
            # Create a human readable name from the ID
            base_name = cid.split(":")[0].replace("-", " ").title()
            if "Gpt" in base_name:
                base_name = base_name.replace("Gpt", "GPT").replace("Oss", "OSS")
            
            if cid == "gemma4:31b-cloud": name = "Gemma 4 31B"
            elif cid == "gemma3:12b-cloud": name = "Gemma 3 12B"
            elif cid == "gpt-oss:20b-cloud": name = "GPT-OSS 20B"
            elif cid == "gpt-oss:120b-cloud": name = "GPT-OSS 120B"
            else: name = base_name

            models.append({
                "id": cid,
                "name": name,
                "provider": "cloud"
            })

        if not models:
            # Absolute fallback
            models.append({"id": "qwen3.5:9b", "name": "Qwen3.5 9B", "provider": "local"})
            
        self._cache = {"models": models, "ollama_running": ollama_running}
        self._cache_time = now
        return self._cache

    async def _stream_ollama(self, url: str, model: str, messages: list[dict]) -> AsyncGenerator[str, None]:
        payload = {"model": model, "messages": messages, "stream": True, "keep_alive": "20m"}
        
        async with aiohttp.ClientSession() as session:
            async with session.post(f"{url}/api/chat", json=payload) as resp:
                if resp.status != 200:
                    error = await resp.text()
                    yield json.dumps({"error": f"Ollama HTTP {resp.status}: {error}"})
                    return
                
                # Filter reasoning blocks if present
                in_think_block = False
                think_buffer = ""
                
                async for line in resp.content:
                    if line:
                        try:
                            data = json.loads(line.decode('utf-8'))

                            # Capture done message with real token metrics
                            if data.get("done"):
                                meta = {}
                                if "eval_count" in data:
                                    meta["eval_count"] = data["eval_count"]
                                if "eval_duration" in data:
                                    meta["eval_duration"] = data["eval_duration"]
                                if "prompt_eval_count" in data:
                                    meta["prompt_eval_count"] = data["prompt_eval_count"]
                                if meta:
                                    yield json.dumps({"done_meta": meta})
                                continue

                            content = data.get("message", {}).get("content", "")
                            if not content:
                                continue
                            
                            # Accumulate and strip <think>...</think> blocks
                            think_buffer += content
                            out = ""
                            while True:
                                if in_think_block:
                                    end = think_buffer.find("</think>")
                                    if end == -1:
                                        think_buffer = ""  # still inside, discard
                                        break
                                    else:
                                        think_buffer = think_buffer[end + len("</think>"):]
                                        in_think_block = False
                                else:
                                    start = think_buffer.find("<think>")
                                    if start == -1:
                                        out += think_buffer
                                        think_buffer = ""
                                        break
                                    else:
                                        out += think_buffer[:start]
                                        think_buffer = think_buffer[start + len("<think>"):]
                                        in_think_block = True
                            
                            if out:
                                yield json.dumps({"token": out})
                        except json.JSONDecodeError:
                            pass

    async def generate_single(self, messages: list[dict], model: str, timeout_secs: float = 10) -> str:
        """Non-streaming LLM call that returns the full response as a string."""
        backend, specific_model = self.resolve_model(model)
        url = OLLAMA_URL if backend == "ollama_local" else OLLAMA_REMOTE_URL

        if not url:
            return ""

        payload = {
            "model": specific_model,
            "messages": messages,
            "stream": False,
            "keep_alive": "20m",
        }

        try:
            session = await self._get_session()
            async with session.post(
                f"{url}/api/chat",
                json=payload,
                timeout=aiohttp.ClientTimeout(total=timeout_secs),
            ) as resp:
                if resp.status != 200:
                    return ""
                data = await resp.json()

                content = data.get("message", {}).get("content", "")

                # Strip <think>...</think> blocks
                import re
                content = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL).strip()

                return content
        except (asyncio.TimeoutError, aiohttp.ClientError, Exception):
            return ""

    async def stream_chat(self, messages: list[dict], model: str) -> AsyncGenerator[str, None]:
        """Main entry point for streaming chat."""
        backend, specific_model = self.resolve_model(model)
        
        if backend == "ollama_local":
            async for token in self._stream_ollama(OLLAMA_URL, specific_model, messages):
                yield token + "\n\n"
        elif backend == "ollama_remote":
            if not OLLAMA_REMOTE_URL:
                yield json.dumps({"error": "OLLAMA_REMOTE_URL not configured"}) + "\n\n"
                return
            async for token in self._stream_ollama(OLLAMA_REMOTE_URL, specific_model, messages):
                yield token + "\n\n"

router = LLMRouter()


# Query Condensation Utility

CONDENSE_PROMPT = """Given the following conversation history and a follow-up question, rewrite the follow-up question to be a standalone search query that contains all necessary context for document retrieval.

Guidelines for rewriting:
1. Preserve technical tax terms from the conversation history if they are relevant to the follow-up question (e.g., use 'transfer', 'succession', or 'cessation' if referring to a business being sold or closed).
2. Maintain search keywords like 'PAYE Settlement Agreement' or 'PSA'.
3. Output ONLY the rewritten query text. Do not include introductory text, explanations, or quotes.

Conversation History:
{history}

Follow-up Question: {query}

Standalone Query:"""


async def condense_query(query: str, chat_history: list[dict], model: str = "gemma3:12b-cloud") -> str:
    """Rewrite a follow-up question into a standalone search query using conversation context."""
    if not chat_history:
        return query

    # Format the history into a readable string
    history_lines = []
    for msg in chat_history[-10:]:  # Use last 10 messages max for condensation
        role = "User" if msg.get("role") == "user" else "Assistant"
        content = msg.get("content", "")
        # Truncate long assistant messages to keep condensation prompt reasonable
        if role == "Assistant" and len(content) > 3000:
            content = content[:3000] + "..."
        history_lines.append(f"{role}: {content}")

    history_str = "\n".join(history_lines)

    messages = [
        {"role": "user", "content": CONDENSE_PROMPT.format(history=history_str, query=query)}
    ]

    result = await router.generate_single(messages, model, timeout_secs=5)
    return result.strip() if result.strip() else query

