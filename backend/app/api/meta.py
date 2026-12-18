from fastapi import APIRouter

from ..cities import CITIES

router = APIRouter(tags=["meta"])


@router.get("/cities")
def cities():
    return CITIES
