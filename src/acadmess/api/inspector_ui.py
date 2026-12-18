"""Unified UI router assembling Portal, Subject Detail, and Slide Inspector routes."""

from fastapi import APIRouter

from acadmess.api.ui.pages_groups import router as groups_pages_router
from acadmess.api.ui.pages_inspector import router as inspector_pages_router
from acadmess.api.ui.pages_landing import router as landing_router
from acadmess.api.ui.pages_local import router as local_router
from acadmess.api.ui.pages_portal import router as portal_router
from acadmess.api.ui.pages_subject import router as subject_router

router = APIRouter(tags=["inspector-ui"])
router.include_router(landing_router)
router.include_router(local_router)
router.include_router(portal_router)
router.include_router(groups_pages_router)
router.include_router(subject_router)
router.include_router(inspector_pages_router)
