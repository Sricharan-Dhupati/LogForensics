"""Bounded planner. No raw log, SQL, identifiers or credentials go to the model."""

import json

from incident_agent.core.models import Contract, Tool


class Plan(Contract):
    tools: list[Tool]


PROMPT = """Choose up to two available read-only tools for investigating a failed SQL run.
Test schema drift against a query edit using history (previous successful SQL), query
(current SQL), schema, previous (old schema) and dependencies. Return only tools."""


class Gemini:
    def __init__(self, settings):
        from google import genai

        if not settings.GEMINI_API_KEY:
            raise ValueError("Gemini requires GEMINI_API_KEY")
        self.client = genai.Client(
            api_key=settings.GEMINI_API_KEY.get_secret_value(), http_options={"timeout": 15000}
        )
        self.settings = settings

    def choose(self, available, kind, usage):
        usage.model_calls += 1
        schema = Plan.model_json_schema()
        tools = schema["properties"]["tools"]
        tools["items"]["enum"] = list(available)
        tools.update(minItems=1, maxItems=min(2, len(available)))
        response = self.client.models.generate_content(
            model=self.settings.IA_MODEL,
            contents=json.dumps({"available": available, "observations": kind}),
            config={
                "system_instruction": PROMPT,
                "response_mime_type": "application/json",
                "response_json_schema": schema,
                "temperature": 0,
                "seed": self.settings.IA_SEED,
            },
        )
        count = getattr(response.usage_metadata, "total_token_count", None)
        usage.tokens = (
            usage.tokens + count if usage.tokens is not None and count is not None else None
        )
        return Plan.model_validate_json(response.text).tools

    def close(self):
        self.client.close()
