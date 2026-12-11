
import os
import json
import logging

from django.shortcuts import render, redirect
from django.http import JsonResponse
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib import messages
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core import signing
from django.views.decorators.http import require_POST
from django.views.decorators.csrf import csrf_protect, csrf_exempt

from .models import (
    UploadedImage,
    UserActivity,
    ImageAnalysisResult,
    DetectedObject,
    OCRResult,
)

from .ai_service import analyze_image
from .ocr_service import extract_text_from_image


logger = logging.getLogger(__name__)


# ==========================================
# CONFIGURATION
# ==========================================

MAX_IMAGE_SIZE = 5 * 1024 * 1024

ALLOWED_EXTENSIONS = [".jpg", ".jpeg", ".png"]
ALLOWED_CONTENT_TYPES = ["image/jpeg", "image/png"]

MOBILE_TOKEN_SALT = "vision_guard_mobile"


# ==========================================
# COMMON IMAGE VALIDATION
# ==========================================

def validate_uploaded_image(image):

    if not image:
        return "No image received."

    if image.size > MAX_IMAGE_SIZE:
        return "Image size must be below 5 MB."

    extension = os.path.splitext(image.name)[1].lower()

    if extension not in ALLOWED_EXTENSIONS:
        return "Only JPG and PNG images are allowed."

    if image.content_type not in ALLOWED_CONTENT_TYPES:
        return "Invalid image content type."

    header = image.read(8)
    image.seek(0)

    is_jpeg = header.startswith(b"\xff\xd8\xff")
    is_png = header.startswith(b"\x89PNG\r\n\x1a\n")

    if not (is_jpeg or is_png):
        return "The uploaded file is not a valid JPG or PNG image."

    if (is_jpeg and extension not in [".jpg", ".jpeg"]) or (
        is_png and extension != ".png"
    ):
        return "Image extension does not match its file type."

    return None


# ==========================================
# WEBSITE - WELCOME PAGE
# ==========================================

def welcome(request):

    if request.user.is_authenticated:
        return redirect("dashboard")

    return render(request, "core/welcome.html")


# ==========================================
# WEBSITE - SIGNUP
# ==========================================

def signup_view(request):

    if request.user.is_authenticated:
        return redirect("dashboard")

    if request.method == "POST":

        email = request.POST.get("email", "").strip().lower()
        password = request.POST.get("password", "")
        confirm_password = request.POST.get("confirm_password", "")

        if not email or not password or not confirm_password:

            messages.error(request, "Please fill in all fields.")

        elif User.objects.filter(username=email).exists():

            messages.error(request, "This email is already registered.")

        elif password != confirm_password:

            messages.error(request, "Passwords do not match.")

        else:

            try:

                validate_password(password)

                User.objects.create_user(
                    username=email,
                    email=email,
                    password=password
                )

                messages.success(
                    request,
                    "Account created successfully. Please log in."
                )

                return redirect("login")

            except ValidationError as error:

                for item in error.messages:
                    messages.error(request, item)

    return render(request, "core/signup.html")


# ==========================================
# WEBSITE - LOGIN
# ==========================================

def login_view(request):

    if request.user.is_authenticated:
        return redirect("dashboard")

    if request.method == "POST":

        email = request.POST.get("email", "").strip().lower()
        password = request.POST.get("password", "")

        user = authenticate(
            request,
            username=email,
            password=password
        )

        if user is not None:

            login(request, user)

            messages.success(
                request,
                "Login successful! Welcome to Vision Guard."
            )

            return redirect("dashboard")

        messages.error(request, "Incorrect email or password.")

    return render(request, "core/login.html")


# ==========================================
# WEBSITE - DASHBOARD
# ==========================================

@login_required
def dashboard(request):

    return render(request, "core/dashboard.html")


# ==========================================
# WEBSITE - LOGOUT
# ==========================================

def logout_view(request):

    logout(request)

    messages.success(
        request,
        "You have been logged out successfully."
    )

    return redirect("welcome")


# ==========================================
# CAMERA IMAGE UPLOAD + YOLO AI ANALYSIS
# ==========================================

@login_required
@require_POST
@csrf_protect
def camera_upload(request):

    image = request.FILES.get("image")

    validation_error = validate_uploaded_image(image)

    if validation_error:
        return JsonResponse({
            "status": "error",
            "message": validation_error
        }, status=400)

    uploaded_image = None

    try:

        uploaded_image = UploadedImage.objects.create(
            user=request.user,
            image=image,
            original_filename=os.path.basename(image.name),
            file_size=image.size
        )

        UserActivity.objects.create(
            user=request.user,
            action="Image Uploaded",
            details=f"Uploaded image: {uploaded_image.original_filename}"
        )

        analysis = ImageAnalysisResult.objects.create(
            image=uploaded_image,
            status="processing",
            provider="Ultralytics",
            model_name="yolov8n.pt"
        )

        try:

            result = analyze_image(uploaded_image.image.path)

            for detected in result["objects"]:

                DetectedObject.objects.create(
                    analysis=analysis,
                    label=detected["label"],
                    confidence=detected["confidence"]
                )

            analysis.description = result["description"]
            analysis.status = "completed"
            analysis.error_message = ""
            analysis.save()

            return JsonResponse({
                "status": "success",
                "message": "Image uploaded and analyzed successfully.",
                "image_id": uploaded_image.id,
                "filename": uploaded_image.original_filename,
                "file_size": uploaded_image.file_size,
                "analysis_id": analysis.id,
                "analysis_status": analysis.status,
                "description": result["description"],
                "objects": result["objects"],
                "total_objects": result["total_objects"]
            })

        except Exception as ai_error:

            logger.exception("YOLO image analysis failed")

            analysis.status = "failed"
            analysis.error_message = str(ai_error)[:1000]
            analysis.save()

            return JsonResponse({
                "status": "success",
                "message": (
                    "Image uploaded successfully, "
                    "but AI analysis failed."
                ),
                "image_id": uploaded_image.id,
                "filename": uploaded_image.original_filename,
                "analysis_id": analysis.id,
                "analysis_status": "failed"
            })

    except Exception:

        logger.exception("Camera image upload failed")

        return JsonResponse({
            "status": "error",
            "message": "Unable to save the image. Please try again."
        }, status=500)


# ==========================================
# MOBILE APP - TOKEN GENERATION
# ==========================================

def create_mobile_token(user):

    return signing.dumps(
        {"user_id": user.id},
        salt=MOBILE_TOKEN_SALT
    )


# ==========================================
# MOBILE APP - SIGNUP API
# ==========================================

@csrf_exempt
@require_POST
def api_signup(request):

    try:

        data = json.loads(request.body)

        name = data.get("name", "").strip()
        email = data.get("email", "").strip().lower()
        password = data.get("password", "")
        confirm_password = data.get("confirm_password", "")

        if not name or not email or not password or not confirm_password:

            return JsonResponse({
                "status": "error",
                "message": "Please fill in all fields."
            }, status=400)

        if "@" not in email or "." not in email.split("@")[-1]:

            return JsonResponse({
                "status": "error",
                "message": "Please enter a valid email address."
            }, status=400)

        if User.objects.filter(username=email).exists():

            return JsonResponse({
                "status": "error",
                "message": "Email is already registered."
            }, status=400)

        if password != confirm_password:

            return JsonResponse({
                "status": "error",
                "message": "Passwords do not match."
            }, status=400)

        validate_password(password)

        user = User.objects.create_user(
            username=email,
            email=email,
            first_name=name,
            password=password
        )

        return JsonResponse({
            "status": "success",
            "message": "Account created successfully.",
            "token": create_mobile_token(user),
            "user": {
                "id": user.id,
                "name": user.first_name,
                "email": user.email
            }
        }, status=201)

    except ValidationError as error:

        return JsonResponse({
            "status": "error",
            "message": error.messages
        }, status=400)

    except (json.JSONDecodeError, UnicodeDecodeError):

        return JsonResponse({
            "status": "error",
            "message": "Invalid request data."
        }, status=400)


# ==========================================
# MOBILE APP - LOGIN API
# ==========================================

@csrf_exempt
@require_POST
def api_login(request):

    try:

        data = json.loads(request.body)

        email = data.get("email", "").strip().lower()
        password = data.get("password", "")

        if not email or not password:

            return JsonResponse({
                "status": "error",
                "message": "Email and password are required."
            }, status=400)

        user = authenticate(
            request,
            username=email,
            password=password
        )

        if user is None:

            return JsonResponse({
                "status": "error",
                "message": "Incorrect email or password."
            }, status=401)

        return JsonResponse({
            "status": "success",
            "message": "Login successful.",
            "token": create_mobile_token(user),
            "user": {
                "id": user.id,
                "name": user.first_name,
                "email": user.email
            }
        })

    except (json.JSONDecodeError, UnicodeDecodeError):

        return JsonResponse({
            "status": "error",
            "message": "Invalid request data."
        }, status=400)


# ==========================================
# OCR - TEXT RECOGNITION API
# ==========================================

@login_required
@require_POST
@csrf_protect
def ocr_upload(request):

    image = request.FILES.get("image")

    validation_error = validate_uploaded_image(image)

    if validation_error:
        return JsonResponse({
            "status": "error",
            "message": validation_error
        }, status=400)

    uploaded_image = None
    ocr_result = None

    try:

        uploaded_image = UploadedImage.objects.create(
            user=request.user,
            image=image,
            original_filename=os.path.basename(image.name),
            file_size=image.size
        )

        ocr_result = OCRResult.objects.create(
            image=uploaded_image,
            language="English",
            status="pending"
        )

        extracted_text = extract_text_from_image(
            uploaded_image.image.path
        )

        ocr_result.extracted_text = extracted_text
        ocr_result.status = "completed"
        ocr_result.save()

        UserActivity.objects.create(
            user=request.user,
            action="OCR Text Recognition",
            details=f"OCR completed for {uploaded_image.original_filename}"
        )

        return JsonResponse({
            "status": "success",
            "message": "Text recognition completed.",
            "image_id": uploaded_image.id,
            "ocr_id": ocr_result.id,
            "extracted_text": extracted_text,
            "has_text": bool(extracted_text)
        })

    except Exception:

        logger.exception("OCR text recognition failed")

        if ocr_result:
            ocr_result.status = "failed"
            ocr_result.save(update_fields=["status"])

        return JsonResponse({
            "status": "error",
            "message": (
                "Unable to recognize text. "
                "Please check the image and OCR installation."
            )
        }, status=500)
