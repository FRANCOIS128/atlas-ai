import httpx2 as http
from fastapi import HTTPException

from atlas.config import Settings


class Ollama:
    def __init__(self, settings: Settings):
        self.url = f"http://127.0.0.1:{settings.ollama_port}/api/"
        self.timeout = settings.model_timeout
        self.name = settings.embedding_model
        self.chat_model = settings.chat_model

    def request(self, endpoint, **payload):
        try:
            with http.Client(base_url=self.url, timeout=self.timeout, trust_env=False) as client:
                response = client.post(endpoint, json=payload) if payload else client.get(endpoint)
                if response.status_code in (408, 504):
                    raise HTTPException(504, "Local model timed out.")
                response.raise_for_status()
                data = response.json()
                if not isinstance(data, dict):
                    raise TypeError
                return data
        except http.TimeoutException:
            raise HTTPException(504, "Local model timed out.") from None
        except http.HTTPError:
            raise HTTPException(
                503, "Local model unavailable. Check Ollama and installed tags."
            ) from None
        except (TypeError, ValueError):
            raise HTTPException(502, "Invalid response from local model.") from None

    def identity(self):
        items = self.request("tags").get("models")
        if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
            raise HTTPException(502, "Invalid model inventory.")
        for item in items:
            if item.get("name") == self.name and item.get("digest"):
                return f"{self.name}@{item['digest']}"
        raise HTTPException(503, "Embedding model is not installed.")

    def embed(self, texts):
        result = self.request("embed", model=self.name, input=texts, truncate=False)
        if result.get("model") != self.name:
            raise HTTPException(409, "Unexpected embedding model in response.")
        return result.get("embeddings")

    def generate(self, messages, schema):
        response = self.request(
            "chat",
            model=self.chat_model,
            messages=messages,
            stream=False,
            format=schema,
            options={"temperature": 0, "seed": 42, "num_ctx": 16384, "num_predict": 1024},
        )
        message = response.get("message")
        if (
            response.get("model") != self.chat_model
            or not isinstance(message, dict)
            or not isinstance(message.get("content"), str)
        ):
            raise HTTPException(502, "Invalid answer from local model.")
        return message["content"]
