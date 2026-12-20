from fastapi import APIRouter, HTTPException
from backend.app.config import settings
from backend.app.schemas.common import SettingsSchema, SettingsUpdateSchema
from backend.app.llm.adapter import LLMAdapter

router = APIRouter(prefix="/settings", tags=["Settings"])

@router.get("", response_model=SettingsSchema)
async def get_settings():
    return SettingsSchema(
        llm_provider=settings.LLM_PROVIDER,
        openai_model=settings.OPENAI_MODEL,
        has_openai_key=bool(settings.OPENAI_API_KEY),
        anthropic_model=settings.ANTHROPIC_MODEL,
        has_anthropic_key=bool(settings.ANTHROPIC_API_KEY),
        ollama_base_url=settings.OLLAMA_BASE_URL,
        ollama_model=settings.OLLAMA_MODEL,
        custom_api_base=settings.CUSTOM_API_BASE,
        custom_model=settings.CUSTOM_MODEL,
        has_custom_key=bool(settings.CUSTOM_API_KEY),
        test_timeout_seconds=settings.TEST_TIMEOUT_SECONDS,
        max_repair_iterations=settings.MAX_REPAIR_ITERATIONS,
        isolation_mode=settings.ISOLATION_MODE
    )

@router.post("", response_model=SettingsSchema)
async def update_settings(payload: SettingsUpdateSchema):
    if payload.llm_provider is not None:
        settings.LLM_PROVIDER = payload.llm_provider
    if payload.openai_api_key is not None:
        settings.OPENAI_API_KEY = payload.openai_api_key
    if payload.openai_model is not None:
        settings.OPENAI_MODEL = payload.openai_model
    if payload.anthropic_api_key is not None:
        settings.ANTHROPIC_API_KEY = payload.anthropic_api_key
    if payload.anthropic_model is not None:
        settings.ANTHROPIC_MODEL = payload.anthropic_model
    if payload.ollama_base_url is not None:
        settings.OLLAMA_BASE_URL = payload.ollama_base_url
    if payload.ollama_model is not None:
        settings.OLLAMA_MODEL = payload.ollama_model
    if payload.custom_api_base is not None:
        settings.CUSTOM_API_BASE = payload.custom_api_base
    if payload.custom_api_key is not None:
        settings.CUSTOM_API_KEY = payload.custom_api_key
    if payload.custom_model is not None:
        settings.CUSTOM_MODEL = payload.custom_model
    if payload.test_timeout_seconds is not None:
        settings.TEST_TIMEOUT_SECONDS = payload.test_timeout_seconds
    if payload.max_repair_iterations is not None:
        settings.MAX_REPAIR_ITERATIONS = payload.max_repair_iterations

    return await get_settings()

@router.post("/test-connection")
async def test_llm_connection():
    adapter = LLMAdapter()
    try:
        res = await adapter.generate_completion("Respond with 'PONG' to verify connection.", temperature=0.0)
        return {
            "status": "connected",
            "provider": adapter.provider,
            "model": adapter.model_name,
            "sample_response": res[:100]
        }
    except Exception as e:
        return {
            "status": "error",
            "provider": adapter.provider,
            "error": str(e)
        }
