from app.api.assistant import router as assistant_router
from app.api.catalog import router as catalog_router
from app.api.configurations import router as configurations_router

__all__ = ["assistant_router", "catalog_router", "configurations_router"]
