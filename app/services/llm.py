from openai import OpenAI
from app.config import settings

class LLM:

    def __init__(self):
        self.client = (
            OpenAI(
                api_key=settings.groq_api_key,
                base_url="https://api.groq.com/openai/v1"
            )
            if settings.groq_api_key else None
        )

    @property
    def available(self):
        return self.client is not None

    def ask(self, system, user, temperature=0.2, json_mode=False):

        if not self.client:
            return None

        kwargs = {
            "model": settings.groq_model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user}
            ],
            "temperature": temperature
        }

        if json_mode:
            kwargs["response_format"] = {
                "type": "json_object"
            }

        response = self.client.chat.completions.create(**kwargs)

        return response.choices[0].message.content


llm = LLM()
