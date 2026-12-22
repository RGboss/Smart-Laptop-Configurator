from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import assistant_router, catalog_router, configurations_router
from app.services import catalog


@asynccontextmanager
async def lifespan(_: FastAPI):
    catalog.ensure_database()
    yield


app = FastAPI(title="AI Product Configuration Assistant", lifespan=lifespan)

catalog.ensure_database()

app.include_router(catalog_router)
app.include_router(configurations_router)
app.include_router(assistant_router)


@app.get("/health")
def health():
    return {"status": "ok"}
