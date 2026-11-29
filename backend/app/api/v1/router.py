from fastapi import APIRouter
from app.api.v1 import auth, health, employees, knowledge_bases, documents, search, chat, leave_balances, leave_applications, reimbursements, users, assistant, conversations

api_router = APIRouter(prefix="/api/v1")

api_router.include_router(auth.
                          router)
api_router.include_router(health.router)
api_router.include_router(employees.router)
api_router.include_router(knowledge_bases.router)
api_router.include_router(documents.router)
api_router.include_router(search.router)
api_router.include_router(chat.router)
api_router.include_router(leave_balances.router)
api_router.include_router(leave_applications.router)
api_router.include_router(reimbursements.router)
api_router.include_router(users.router)
api_router.include_router(assistant.router)
api_router.include_router(conversations.router)
