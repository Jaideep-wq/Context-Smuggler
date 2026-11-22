"""OIDC-authenticated entry point for scheduled Calendar reconciliation."""

import asyncio
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from google.auth import exceptions as google_auth_exceptions
from google.auth.transport.requests import Request as GoogleAuthRequest
from google.oauth2 import id_token

from context_smuggler.services.live_runtime import LiveRuntime

router = APIRouter()


@router.post("/internal/reconcile", include_in_schema=False)
async def reconcile(
    request: Request,
    authorization: Annotated[str | None, Header()] = None,
) -> Response:
    runtime = request.app.state.runtime
    if not isinstance(runtime, LiveRuntime):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    email = runtime.settings.scheduler_service_account_email
    audience = runtime.settings.scheduler_oidc_audience
    if not email or not audience:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED)
    try:
        claims = await asyncio.to_thread(
            id_token.verify_oauth2_token, token, GoogleAuthRequest(), audience
        )
    except google_auth_exceptions.TransportError as error:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE) from error
    except (ValueError, google_auth_exceptions.GoogleAuthError) as error:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED) from error
    if claims.get("email") != email or claims.get("email_verified") is not True:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN)

    result = await runtime.reconcile_calendars()
    if result is None:
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    return JSONResponse(
        {
            "scanned": result.scanned,
            "reconnect_required": result.reconnect_required,
            "unavailable": result.unavailable,
        },
        status_code=(
            status.HTTP_503_SERVICE_UNAVAILABLE if result.unavailable else status.HTTP_200_OK
        ),
    )
