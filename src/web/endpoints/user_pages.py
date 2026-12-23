from fastapi import APIRouter
from fastapi.responses import FileResponse

router = APIRouter()


# Face scan: step 1 of registering, and updating the profile photo
@router.get("/face-capture", response_class=FileResponse)
async def face_capture_page():
    return FileResponse("ui/capture.html")


# Register form, opened after the face scan
@router.get("/register", response_class=FileResponse)
async def register_page():
    return FileResponse("ui/register.html")


# Email and password; sends the OTP
@router.get("/login", response_class=FileResponse)
async def login_page():
    return FileResponse("ui/login.html")


# OTP form; finishes the login
@router.get("/verify-otp", response_class=FileResponse)
async def verify_otp_page():
    return FileResponse("ui/otp.html")


# Forgot and reset password
@router.get("/forgot-password", response_class=FileResponse)
async def forgot_password_page():
    return FileResponse("ui/forgot.html")


# Own details, username and face photo
@router.get("/profile", response_class=FileResponse)
async def profile_page():
    return FileResponse("ui/profile.html")


# Photos the user appears in
@router.get("/matched-photos", response_class=FileResponse)
async def matched_photos_page():
    return FileResponse("ui/my-photos.html")
