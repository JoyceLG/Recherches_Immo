from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from recherches_immo.api.deps import CurrentUser, DbSession
from recherches_immo.domain.enums import Role
from recherches_immo.domain.models import Search, User
from recherches_immo.schemas.search import SearchCreate, SearchOut, SearchUpdate

router = APIRouter(prefix="/searches", tags=["searches"])


def _get_editable(db: DbSession, search_id: int, user: User) -> Search:
    search = db.get(Search, search_id)
    if search is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Recherche introuvable.")
    if user.role != Role.ADMIN and search.owner_id not in (None, user.id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Recherche d'un autre membre.")
    return search


@router.get("", response_model=list[SearchOut])
def list_searches(db: DbSession, _user: CurrentUser) -> list[Search]:
    # Le foyer partage ses recherches : tout le monde les voit.
    return list(db.scalars(select(Search).order_by(Search.name)))


@router.get("/{search_id}", response_model=SearchOut)
def get_search(search_id: int, db: DbSession, _user: CurrentUser) -> Search:
    search = db.get(Search, search_id)
    if search is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Recherche introuvable.")
    return search


@router.post("", response_model=SearchOut, status_code=status.HTTP_201_CREATED)
def create_search(body: SearchCreate, db: DbSession, user: CurrentUser) -> Search:
    search = Search(
        name=body.name,
        owner_id=user.id,
        active=body.active,
        criteria=body.criteria.model_dump(mode="json"),
        check_interval_minutes=body.check_interval_minutes,
        source_ids=body.source_ids,
        notify=body.notify.model_dump(mode="json"),
    )
    db.add(search)
    db.commit()
    return search


@router.patch("/{search_id}", response_model=SearchOut)
def update_search(search_id: int, body: SearchUpdate, db: DbSession, user: CurrentUser) -> Search:
    search = _get_editable(db, search_id, user)
    changes = body.model_dump(exclude_unset=True, mode="json")
    for key, value in changes.items():
        if value is None and key != "source_ids":
            continue
        setattr(search, key, value)
    if changes.keys() & {"criteria", "active", "source_ids"}:
        search.needs_rematch = True  # le worker recalcule les biens correspondants
    db.commit()
    return search


@router.delete("/{search_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_search(search_id: int, db: DbSession, user: CurrentUser) -> None:
    db.delete(_get_editable(db, search_id, user))
    db.commit()
