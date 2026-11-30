from contextlib import asynccontextmanager
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy import text
from app.core.config import settings
from app.core.context import system_admin_context, tenant_id_context
from app.core.rls import set_request_rls_context

class RLSAsyncSession(AsyncSession):
    """AsyncSession that restores transaction-local RLS context after commit."""

    async def commit(self) -> None:
        await super().commit()
        school_id = self.info.get("rls_school_id") or tenant_id_context.get()
        is_system_admin = bool(
            self.info.get("rls_is_system_admin") or system_admin_context.get()
        )
        if school_id or is_system_admin:
            await set_request_rls_context(
                self,
                school_id=school_id,
                is_system_admin=is_system_admin,
            )


_engine_kwargs: dict = {
    "echo": False,
    "pool_pre_ping": True,
    "pool_recycle": 1800,
}
if "sqlite" not in settings.database_url:
    _engine_kwargs.update({
        "pool_size": 20,
        "max_overflow": 20,
    })
if "asyncpg" in settings.database_url:
    _engine_kwargs["connect_args"] = {"command_timeout": 30}

engine = create_async_engine(settings.database_url, **_engine_kwargs)
AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=RLSAsyncSession,
    expire_on_commit=False,
)

class Base(DeclarativeBase):
    pass


@asynccontextmanager
async def ws_db_session(
    *,
    school_id: str | None = None,
    is_system_admin: bool = False,
):
    """Open a short-lived RLS-scoped session for WebSocket auth/message persistence."""
    async with AsyncSessionLocal() as session:
        if school_id or is_system_admin:
            await set_request_rls_context(
                session,
                school_id=school_id,
                is_system_admin=is_system_admin,
            )
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        finally:
            if session.in_transaction():
                await session.rollback()
            try:
                await session.execute(text("RESET ALL"))
            except Exception:
                pass

async def get_db() -> AsyncSession:
    """
    Generate a database session with Postgres RLS context correctly set.
    """
    school_id = tenant_id_context.get()
    is_system_admin = system_admin_context.get()
    
    async with AsyncSessionLocal() as session:
        # 1. Start a transaction and set the tenant context
        # SET LOCAL ensures the setting only lasts for the current transaction
        if school_id or is_system_admin:
            await set_request_rls_context(
                session,
                school_id=school_id,
                is_system_admin=is_system_admin,
            )
        
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        finally:
            # 2. Strict RESET ALL before returning the connection to the pool.
            # Rollback first so RESET ALL does not run inside an aborted transaction.
            if session.in_transaction():
                await session.rollback()
            await session.execute(text("RESET ALL"))
            await session.close()
