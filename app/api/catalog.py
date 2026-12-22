from fastapi import APIRouter, HTTPException, Query

from app.models import Component
from app.services import catalog

router = APIRouter(tags=["catalog"])


@router.get("/products", response_model=list[Component])
def list_products(
    category: str | None = Query(default=None, description="Optional category filter."),
    max_price_inr: int | None = Query(default=None, ge=0),
):
    return catalog.list_components(category=category, max_price_inr=max_price_inr)


@router.get("/products/{product_id}", response_model=Component)
def get_product(product_id: int):
    product = catalog.get_component(product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return product


@router.get("/components", response_model=list[Component])
def list_components(
    category: str | None = Query(default=None, description="Category such as ram, processor, gpu."),
    max_price_inr: int | None = Query(default=None, ge=0),
):
    return catalog.list_components(category=category, max_price_inr=max_price_inr)


@router.get("/components/{component_id}", response_model=Component)
def get_component(component_id: int):
    component = catalog.get_component(component_id)
    if component is None:
        raise HTTPException(status_code=404, detail="Component not found")
    return component
