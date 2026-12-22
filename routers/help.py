"""Yardım / kullanım kılavuzu (giriş yapmış kullanıcılar; içerik docs/*.md)."""
from typing import Optional

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

import auth
import database
import help_docs
import models
from web import DOCS_DIR, templates

router = APIRouter()


def _help_response(request: Request, user: models.User, slug: Optional[str] = None):
    pages = help_docs.list_pages(DOCS_DIR)
    page = help_docs.get_page(DOCS_DIR, slug) if slug else None
    if slug and not page:
        return templates.TemplateResponse(
            "yardim.html",
            {"request": request, "user": user, "pages": pages, "page": None, "not_found": True,
             "prev_page": None, "next_page": None},
            status_code=404,
        )
    idx = next((i for i, p in enumerate(pages) if page and p.slug == page.slug), None)
    return templates.TemplateResponse(
        "yardim.html",
        {
            "request": request, "user": user, "pages": pages, "page": page, "not_found": False,
            "prev_page": pages[idx - 1] if idx else None,
            "next_page": pages[idx + 1] if idx is not None and idx + 1 < len(pages) else None,
        },
    )


@router.get("/yardim", response_class=HTMLResponse)
def help_index(request: Request, db: Session = Depends(database.get_db)):
    user = auth.get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/", status_code=303)
    return _help_response(request, user)


@router.get("/yardim/{slug}", response_class=HTMLResponse)
def help_page(slug: str, request: Request, db: Session = Depends(database.get_db)):
    user = auth.get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/", status_code=303)
    return _help_response(request, user, slug)
