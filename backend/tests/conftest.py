from collections.abc import Generator

import pytest

from app.ai import clear_ai_cache
from app.core.config import get_settings


@pytest.fixture(autouse=True)
def reset_settings_and_ai_cache() -> Generator[None, None, None]:
    get_settings.cache_clear()
    clear_ai_cache()
    yield
    get_settings.cache_clear()
    clear_ai_cache()
