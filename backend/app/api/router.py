from fastapi import APIRouter

from .analysis import router as analysis_router
from .assignments import router as assignments_router
from .auth import router as auth_router
from .classes import router as classes_router
from .credits import router as credits_router
from .media import router as media_router
from .organisations import router as organisations_router
from .submissions import router as submissions_router
from .user import router as user_router

api_router = APIRouter(prefix="/api")
api_router.include_router(auth_router)
api_router.include_router(analysis_router)
api_router.include_router(user_router)
api_router.include_router(credits_router)
api_router.include_router(organisations_router)
api_router.include_router(classes_router)
api_router.include_router(assignments_router)
api_router.include_router(submissions_router)
api_router.include_router(media_router)
