import httpx
from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel

from recherches_immo.api.deps import CurrentUser
from recherches_immo.services import geo

router = APIRouter(prefix="/geo", tags=["geo"])


class CommuneOut(BaseModel):
    insee: str
    name: str
    postal_codes: list[str]
    departement: str | None
    lat: float | None
    lon: float | None


@router.get("/communes", response_model=list[CommuneOut])
def communes(_user: CurrentUser, q: str = Query(min_length=2, max_length=80)) -> list[geo.Commune]:
    try:
        return geo.search_communes(q)
    except httpx.HTTPError as exc:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, "Service des communes indisponible."
        ) from exc
