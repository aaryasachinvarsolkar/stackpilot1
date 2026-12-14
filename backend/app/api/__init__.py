"""Allow services to import API schemas without registering routes."""

__all__ = ["router"]


def __getattr__(name: str):
    if name == "router":
        from app.api.routes import router

        return router
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
