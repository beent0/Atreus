"""Signing in with a password or Google, and out."""
from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel

from backend import auth, google_auth

router = APIRouter()

class LoginModel(BaseModel):
    password: str

@router.get("/api/auth/status")
def login_status(request: Request):
    return {"required": auth.required(), "signed_in": auth.signed_in(request.headers),
            "password": bool(auth.password()), "google": google_auth.enabled()}

@router.post("/api/auth/login")
def login(given: LoginModel, request: Request):
    if not auth.password():
        raise HTTPException(status_code=400, detail="This server asks for no password")
    outcome = auth.check_password(given.password, request.client.host if request.client else "")
    if outcome == "wait":
        raise HTTPException(status_code=429, detail="Too many wrong passwords. Wait a minute.")
    if outcome == "wrong":
        raise HTTPException(status_code=401, detail="Wrong password")
    token = auth.start_session()
    return keep_session(JSONResponse({"token": token}), token, request.url.scheme == "https")

def keep_session(response, token: str, secure: bool):
    response.set_cookie(auth.COOKIE, token, max_age=auth.LIFETIME, httponly=True, samesite="lax", secure=secure)
    return response

STATE_COOKIE = "atreus_google"

@router.get("/api/auth/google/start")
def google_start(request: Request, moved: bool = False, app_challenge: str = Query("", alias="app")):
    if not google_auth.enabled():
        raise HTTPException(status_code=404, detail="Google sign-in is not set up")
    if app_challenge and not google_auth.is_challenge(app_challenge):
        raise HTTPException(status_code=400, detail="Not an app's challenge")
    # The state cookie must be on the address Google sends the browser back to
    if not moved and not google_auth.is_public_host(request.headers.get("host", "")):
        asked = f"&app={app_challenge}" if app_challenge else ""
        return RedirectResponse(f"{google_auth.public_url()}/api/auth/google/start?moved=1{asked}", status_code=303)
    url, kept = google_auth.begin(app_challenge)
    response = RedirectResponse(url, status_code=303)
    response.set_cookie(STATE_COOKIE, kept, max_age=google_auth.WAIT, httponly=True, samesite="lax",
                        secure=google_auth.public_url().startswith("https:"))
    return response

@router.get("/api/auth/google/callback")
def google_callback(request: Request, code: str = "", state: str = ""):
    try:
        if not google_auth.enabled():
            raise google_auth.Refused("failed")
        email, app_challenge = google_auth.finish(code, state, request.cookies.get(STATE_COOKIE, ""))
    except google_auth.Refused as refused:
        return RedirectResponse(f"/?signin={refused.reason}", status_code=303)
    if app_challenge:
        response = back_to_app(google_auth.app_code(email, app_challenge))
    else:
        response = keep_session(RedirectResponse("/", status_code=303), auth.start_google_session(email),
                                google_auth.public_url().startswith("https:"))
    response.delete_cookie(STATE_COOKIE)
    return response

def back_to_app(code: str):
    link = f"atreus://signed-in?code={code}"  # letters, digits, dots, - and _ only
    # Not followed by itself: any app can start this sign-in, so someone says yes to it
    return HTMLResponse(f'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
                        f'<title>Atreus</title><p>Sign the Atreus app on this phone in?</p>'
                        f'<p>Tap only if you have just asked for this in the app.</p>'
                        f'<p><a href="{link}">Sign in the app</a></p>')

class AppCodeModel(BaseModel):
    code: str
    verifier: str

@router.post("/api/auth/google/app-token")
def google_app_token(given: AppCodeModel):
    try:
        if not google_auth.enabled():
            raise google_auth.Refused("failed")
        email = google_auth.redeem(given.code, given.verifier)
    except google_auth.Refused:
        raise HTTPException(status_code=401, detail="Google sign-in did not finish. Try again.")
    return {"token": auth.start_google_session(email)}

@router.post("/api/auth/logout")
def logout(request: Request):
    for token in auth.tokens(request.headers):
        auth.end_session(token)
    response = JSONResponse({"status": "success"})
    response.delete_cookie(auth.COOKIE)
    return response
