import pytest

from visa_copilot.catalog import Catalog
from visa_copilot.config import DEFAULT_DATA_DIR
from visa_copilot.retrieval import KnowledgeBase


@pytest.fixture(scope="session")
def kb() -> KnowledgeBase:
    return KnowledgeBase.from_directory(DEFAULT_DATA_DIR / "kb")


@pytest.fixture(scope="session")
def catalog() -> Catalog:
    return Catalog.load(DEFAULT_DATA_DIR)
