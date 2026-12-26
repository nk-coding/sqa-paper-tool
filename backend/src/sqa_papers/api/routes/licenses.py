"""The open-source licences of the server's Python packages (*Settings → About*), for signed-in users: the
exact versions a server runs are nobody else's business. What the browser downloads has its list beside
it (``third-party-licenses.json``, made by the frontend build)."""

from fastapi import APIRouter, Depends

from ... import notices
from ..deps import current_user
from ..errors import api_error

router = APIRouter(prefix="/licenses", tags=["licenses"], dependencies=[Depends(current_user)])


@router.get("")
def list_packages() -> list[dict]:
    return notices.packages()


@router.get("/{name}")
def license_text(name: str) -> dict:
    """The licence texts one package ships ("" when it ships none)."""
    text = notices.text(name)
    if text is None:
        raise api_error(404, "no such package")
    return {"name": name, "text": text}
