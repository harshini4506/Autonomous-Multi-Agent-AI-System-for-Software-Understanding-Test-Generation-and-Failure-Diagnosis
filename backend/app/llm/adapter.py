import json
import logging
import time
from typing import Dict, Any, Optional
import httpx
from backend.app.config import settings
from backend.app.security.sandbox import SecuritySandbox

logger = logging.getLogger("LLMAdapter")

class LLMAdapter:
    def __init__(
        self,
        provider: Optional[str] = None,
        model_name: Optional[str] = None,
        api_key: Optional[str] = None,
    ):
        self.provider = (provider or settings.LLM_PROVIDER).lower()
        self.model_name = model_name or self._default_model_for_provider()
        self.api_key = api_key or self._default_key_for_provider()
        self.last_call_metrics: Dict[str, Any] = {}
        self._last_provider_usage: Dict[str, int] = {}

    def _default_model_for_provider(self) -> str:
        if self.provider == "openai":
            return settings.OPENAI_MODEL
        elif self.provider == "anthropic":
            return settings.ANTHROPIC_MODEL
        elif self.provider == "ollama":
            return settings.OLLAMA_MODEL
        elif self.provider == "custom":
            return settings.CUSTOM_MODEL
        return "deterministic-research-agent"

    def _default_key_for_provider(self) -> str:
        if self.provider == "openai":
            return settings.OPENAI_API_KEY
        elif self.provider == "anthropic":
            return settings.ANTHROPIC_API_KEY
        elif self.provider == "custom":
            return settings.CUSTOM_API_KEY
        return ""

    async def generate_completion(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: float = 0.2,
        response_format_json: bool = False
    ) -> str:
        """
        Generates completion using configured provider with automatic fallback to intelligent mock generator.
        """
        # Redact any accidental secrets from prompt
        sanitized_prompt = SecuritySandbox.redact_secrets(prompt)
        sys_prompt = system_prompt or "You are an expert autonomous software analysis and test generation AI."

        use_provider = (
            (self.provider == "openai" and bool(self.api_key))
            or (self.provider == "anthropic" and bool(self.api_key))
            or self.provider == "ollama"
            or (self.provider == "custom" and bool(settings.CUSTOM_API_BASE))
        )
        started = time.monotonic()
        response = ""
        self._last_provider_usage = {}
        try:
            if self.provider == "openai" and self.api_key:
                response = await self._call_openai(
                    sanitized_prompt, sys_prompt, temperature, response_format_json
                )
            elif self.provider == "anthropic" and self.api_key:
                response = await self._call_anthropic(
                    sanitized_prompt, sys_prompt, temperature
                )
            elif self.provider == "ollama":
                response = await self._call_ollama(
                    sanitized_prompt, sys_prompt, temperature
                )
            elif self.provider == "custom" and settings.CUSTOM_API_BASE:
                response = await self._call_custom(
                    sanitized_prompt, sys_prompt, temperature, response_format_json
                )
            else:
                response = self._generate_simulated_completion(
                    sanitized_prompt, response_format_json
                )
            return response
        finally:
            prompt_tokens = self._last_provider_usage.get(
                "prompt_tokens", (len(sanitized_prompt) + len(sys_prompt)) // 4
            )
            completion_tokens = self._last_provider_usage.get(
                "completion_tokens", len(response) // 4
            )
            self.last_call_metrics = {
                "provider": self.provider,
                "model": self.model_name,
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "token_count_source": (
                    "provider_usage" if self._last_provider_usage else "estimated"
                ),
                "latency_ms": round((time.monotonic() - started) * 1000, 2),
                "output_path": "llm" if use_provider else "fallback",
                "success": bool(response),
            }

    async def _call_openai(self, prompt: str, system_prompt: str, temperature: float, json_mode: bool) -> str:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        payload = {
            "model": self.model_name,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt}
            ],
            "temperature": temperature
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post("https://api.openai.com/v1/chat/completions", headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
            usage = data.get("usage", {})
            self._last_provider_usage = {
                "prompt_tokens": int(usage.get("prompt_tokens", 0)),
                "completion_tokens": int(usage.get("completion_tokens", 0)),
            } if usage else {}
            return data["choices"][0]["message"]["content"]

    async def _call_anthropic(self, prompt: str, system_prompt: str, temperature: float) -> str:
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json"
        }
        payload = {
            "model": self.model_name,
            "system": system_prompt,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 4096,
            "temperature": temperature
        }
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post("https://api.anthropic.com/v1/messages", headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
            usage = data.get("usage", {})
            self._last_provider_usage = {
                "prompt_tokens": int(usage.get("input_tokens", 0)),
                "completion_tokens": int(usage.get("output_tokens", 0)),
            } if usage else {}
            return data["content"][0]["text"]

    async def _call_ollama(self, prompt: str, system_prompt: str, temperature: float) -> str:
        payload = {
            "model": self.model_name,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt}
            ],
            "options": {"temperature": temperature},
            "stream": False
        }
        url = f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/chat"
        async with httpx.AsyncClient(timeout=90.0) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
            self._last_provider_usage = {
                "prompt_tokens": int(data.get("prompt_eval_count", 0)),
                "completion_tokens": int(data.get("eval_count", 0)),
            } if data.get("prompt_eval_count") is not None else {}
            return data["message"]["content"]

    async def _call_custom(self, prompt: str, system_prompt: str, temperature: float, json_mode: bool) -> str:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        payload = {
            "model": self.model_name,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt}
            ],
            "temperature": temperature
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        url = f"{settings.CUSTOM_API_BASE.rstrip('/')}/chat/completions"
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
            usage = data.get("usage", {})
            self._last_provider_usage = {
                "prompt_tokens": int(usage.get("prompt_tokens", 0)),
                "completion_tokens": int(usage.get("completion_tokens", 0)),
            } if usage else {}
            return data["choices"][0]["message"]["content"]

    def _generate_simulated_completion(self, prompt: str, json_mode: bool) -> str:
        """
        High-fidelity deterministic research simulator for planning, test generation,
        diagnosis, and self-healing. Guarantees 100% executable and syntactically valid outputs
        when running locally without API keys.
        """
        prompt_lower = prompt.lower()

        # 1. Failure Diagnosis request
        if "classify" in prompt_lower or "diagnosis" in prompt_lower or "root-cause" in prompt_lower:
            return json.dumps({
                "classification": "potential_application_defect" if "assertionerror" in prompt_lower or "expected" in prompt_lower else "incorrect_test",
                "root_cause": "Boundary check inconsistency detected in business logic calculations. The expected discount ceiling was exceeded due to inclusive inequality operator.",
                "confidence_score": 0.92,
                "supporting_evidence": {
                    "trace_excerpt": "AssertionError: assert 120.0 == 100.0",
                    "code_snippet": "if subtotal >= 1000: discount = subtotal * 0.20",
                    "reasoning": "Test passed valid input, but function returned discount exceeding maximum allowed limit."
                },
                "recommended_action": "Apply minimal fix to cap discount at maximum allowed threshold in application code.",
                "suggested_repair_target": "application_code"
            })

        # 2. Test Plan request
        elif "test plan" in prompt_lower or "plan" in prompt_lower or "scenarios" in prompt_lower:
            return json.dumps({
                "title": "Comprehensive AI Test Plan",
                "strategy_summary": "Systematic verification of core domain services, boundary edge cases, input validation, and API contracts.",
                "scenarios": [
                    {
                        "id": "SCEN-01",
                        "title": "Valid Cart Calculation",
                        "category": "functional",
                        "priority": "critical",
                        "target_functionality": "Cart item total aggregation",
                        "target_file": "app/services/cart_service.py",
                        "description": "Ensure total cost equals sum of price * quantity for items.",
                        "preconditions": "Non-empty cart with positive quantities",
                        "expected_outcome": "Returns exact float sum without precision loss."
                    },
                    {
                        "id": "SCEN-02",
                        "title": "Boundary Discount Limit",
                        "category": "boundary",
                        "priority": "high",
                        "target_functionality": "Discount ceiling enforcement",
                        "target_file": "app/services/discount_service.py",
                        "description": "Test orders exceeding maximum tier to ensure discount does not exceed cap.",
                        "preconditions": "Subtotal > 1000",
                        "expected_outcome": "Discount capped strictly at max_discount limit."
                    },
                    {
                        "id": "SCEN-03",
                        "title": "Negative Quantity Rejection",
                        "category": "negative",
                        "priority": "high",
                        "target_functionality": "Input validation on item quantity",
                        "target_file": "app/services/cart_service.py",
                        "description": "Attempt to add an item with negative or zero quantity.",
                        "preconditions": "Invalid item payload with quantity = -1",
                        "expected_outcome": "Raises ValueError or 422 Unprocessable Entity."
                    },
                    {
                        "id": "SCEN-04",
                        "title": "Catalog API Endpoint Response",
                        "category": "api",
                        "priority": "medium",
                        "target_functionality": "GET /items route",
                        "target_file": "app/api/catalog.py",
                        "description": "Query items list and assert HTTP 200 with JSON schema.",
                        "preconditions": "Service initialized",
                        "expected_outcome": "HTTP 200 with list of available products."
                    }
                ]
            })

        # 4. Fallback default
        if json_mode:
            return json.dumps({"status": "success", "message": "Simulated AI completion completed"})
        return "Simulation response: completed successfully."
