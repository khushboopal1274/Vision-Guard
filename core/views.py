
import os
import json
import logging
import secrets
import string

from datetime import timedelta

from .models import CurrencyScan
from .currency_recognition import analyze_currency_image
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.hashers import make_password, check_password
from django.contrib.auth.tokens import default_token_generator
from django.core import signing
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
import resend
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import render, redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from django.views.decorators.csrf import csrf_exempt, csrf_protect
from django.views.decorators.http import require_POST

from .models import (
    EmailOTP,
    UploadedImage,
    UserActivity,
    ImageAnalysisResult,
    DetectedObject,
    OCRResult,
)

from .ai_service import analyze_image
from .ocr_service import extract_text_from_image
from .currency_recognition import analyze_currency_image

logger = logging.getLogger(__name__)


MAX_IMAGE_SIZE = 5 * 1024 * 1024

ALLOWED_EXTENSIONS = [
    ".jpg",
    ".jpeg",
    ".jfif",
    ".png",
]

ALLOWED_CONTENT_TYPES = [
    "image/jpeg",
    "image/pjpeg",
    "image/png",
    "application/octet-stream",
]


MOBILE_TOKEN_SALT = "vision_guard_mobile"

OTP_EXPIRY_MINUTES = 5
OTP_MAX_ATTEMPTS = 5
OTP_RESEND_SECONDS = 60


# =====================================================
# COMMON HELPERS
# =====================================================

def json_error(message, status=400):
    return JsonResponse({
        "status": "error",
        "message": message
    }, status=status)


def record_user_activity(user, action, details=""):
    try:
        UserActivity.objects.create(
            user=user,
            action=action,
            details=details
        )
    except Exception:
        logger.exception("Could not save user activity.")


def generate_otp():
    return "".join(
        secrets.choice(string.digits)
        for _ in range(6)
    )


# =====================================================
# EMAIL OTP
# =====================================================

def send_resend_email(to_email, subject, email_message):
    api_key = getattr(settings, "RESEND_API_KEY", "").strip()
    from_email = getattr(settings, "RESEND_FROM_EMAIL", "").strip()

    if not api_key:
        raise ValueError("RESEND_API_KEY is not configured.")

    if not from_email:
        raise ValueError("RESEND_FROM_EMAIL is not configured.")

    resend.api_key = api_key

    return resend.Emails.send({
        "from": from_email,
        "to": [to_email],
        "subject": subject,
        "text": email_message,
    })


def send_email_otp(email, purpose):
    email = email.strip().lower()

    previous = EmailOTP.objects.filter(
        email=email,
        purpose=purpose
    ).order_by("-created_at").first()

    if previous:
        elapsed = timezone.now() - previous.created_at

        if elapsed < timedelta(seconds=OTP_RESEND_SECONDS):
            raise ValueError(
                "Please wait 60 seconds before requesting another OTP."
            )

    otp = generate_otp()

    EmailOTP.objects.filter(
        email=email,
        purpose=purpose
    ).delete()

    record = EmailOTP.objects.create(
        email=email,
        purpose=purpose,
        code_hash=make_password(otp),
        expires_at=timezone.now() + timedelta(
            minutes=OTP_EXPIRY_MINUTES
        )
    )

    subject = (
        "Verify your Vision Guard account"
        if purpose == "signup"
        else "Vision Guard password reset OTP"
    )

    email_message = (
        f"Your Vision Guard verification code is: {otp}\n\n"
        f"This code expires in {OTP_EXPIRY_MINUTES} minutes.\n"
        "Do not share this code with anyone."
    )

    try:
        send_resend_email(email, subject, email_message)

    except Exception:
        record.delete()
        logger.exception("Unable to send OTP email through Resend.")
        raise

    return record


# =====================================================
# IMAGE VALIDATION
# =====================================================


def validate_uploaded_image(image):
    if not image:
        return "No image received."

    if image.size <= 0:
        return "The uploaded image is empty."

    if image.size > MAX_IMAGE_SIZE:
        return "Image size must be below 5 MB."

    extension = os.path.splitext(image.name)[1].lower()

    if extension not in ALLOWED_EXTENSIONS:
        return "Only JPG, JPEG, JFIF and PNG images are allowed."

    if image.content_type not in ALLOWED_CONTENT_TYPES:
        return "Invalid image content type."

    header = image.read(8)
    image.seek(0)

    is_jpeg = header.startswith(b"\xff\xd8\xff")
    is_png = header.startswith(b"\x89PNG\r\n\x1a\n")

    if not (is_jpeg or is_png):
        return "Invalid image. Please upload a genuine JPG, JPEG, JFIF or PNG file."

    if is_jpeg and extension not in [".jpg", ".jpeg", ".jfif"]:
        return "Image extension does not match its file type."

    if is_png and extension != ".png":
        return "Image extension does not match its file type."

    return None


# =====================================================
# WELCOME PAGE
# =====================================================

def welcome(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    return render(request, "core/welcome.html")


# =====================================================
# SIGNUP
# =====================================================

def signup_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    if request.method == "POST":
        email = request.POST.get("email", "").strip().lower()
        password = request.POST.get("password", "")
        confirm_password = request.POST.get("confirm_password", "")

        if not email or not password or not confirm_password:
            messages.error(request, "Please fill in all fields.")
            return render(request, "core/signup.html")

        if "@" not in email or "." not in email.split("@")[-1]:
            messages.error(request, "Please enter a valid email address.")
            return render(request, "core/signup.html")

        if User.objects.filter(username__iexact=email).exists():
            messages.error(request, "This email is already registered.")
            return render(request, "core/signup.html")

        if password != confirm_password:
            messages.error(request, "Passwords do not match.")
            return render(request, "core/signup.html")

        try:
            validate_password(password)

            request.session["pending_signup"] = {
                "email": email,
                "password_hash": make_password(password),
            }

            send_email_otp(email, "signup")

            messages.success(
                request,
                "A verification code has been sent to your email."
            )

            return redirect("verify_otp")

        except ValidationError as error:
            for item in error.messages:
                messages.error(request, item)

        except Exception:
            logger.exception("Signup process failed.")
            messages.error(
                request,
                "Unable to send verification email. Please try again later."
            )

    return render(request, "core/signup.html")


# =====================================================
# VERIFY SIGNUP OTP
# =====================================================

def verify_otp(request):
    pending = request.session.get("pending_signup")

    if not pending:
        messages.error(
            request,
            "Please start the signup process first."
        )
        return redirect("signup")

    email = pending.get("email", "")

    if request.method == "POST":
        otp = request.POST.get("otp", "").strip()

        if len(otp) != 6 or not otp.isdigit():
            messages.error(request, "Enter a valid six-digit OTP.")
            return render(
                request,
                "core/verify_otp.html",
                {"email": email}
            )

        record = EmailOTP.objects.filter(
            email=email,
            purpose="signup"
        ).order_by("-created_at").first()

        if not record:
            messages.error(
                request,
                "OTP not found. Please request a new one."
            )
            return render(
                request,
                "core/verify_otp.html",
                {"email": email}
            )

        if timezone.now() > record.expires_at:
            record.delete()
            messages.error(
                request,
                "OTP expired. Please request a new one."
            )
            return render(
                request,
                "core/verify_otp.html",
                {"email": email}
            )

        if record.attempts >= OTP_MAX_ATTEMPTS:
            record.delete()
            messages.error(
                request,
                "Too many attempts. Please request a new OTP."
            )
            return render(
                request,
                "core/verify_otp.html",
                {"email": email}
            )

        if not check_password(otp, record.code_hash):
            record.attempts += 1
            record.save(update_fields=["attempts"])

            messages.error(request, "Incorrect OTP. Please try again.")

            return render(
                request,
                "core/verify_otp.html",
                {"email": email}
            )

        if User.objects.filter(username__iexact=email).exists():
            record.delete()
            request.session.pop("pending_signup", None)

            messages.error(
                request,
                "This email is already registered."
            )
            return redirect("signup")

        try:
            with transaction.atomic():
                user = User.objects.create(
                    username=email,
                    email=email,
                    password=pending["password_hash"]
                )

                record.delete()

                UserActivity.objects.create(
                    user=user,
                    action="Account Created",
                    details="Email OTP verification completed."
                )

        except Exception:
            logger.exception("User account creation failed.")
            messages.error(
                request,
                "Unable to create your account. Please try again."
            )
            return redirect("signup")

        request.session.pop("pending_signup", None)

        messages.success(
            request,
            "Email verified. Your account has been created. Please log in."
        )

        return redirect("login")

    return render(
        request,
        "core/verify_otp.html",
        {"email": email}
    )


# =====================================================
# RESEND SIGNUP OTP
# =====================================================

@require_POST
def resend_otp(request):
    pending = request.session.get("pending_signup")

    if not pending:
        messages.error(request, "Please start signup again.")
        return redirect("signup")

    try:
        send_email_otp(pending["email"], "signup")

        messages.success(
            request,
            "A new OTP has been sent to your email."
        )

    except ValueError as error:
        messages.error(request, str(error))

    except Exception:
        logger.exception("OTP resend failed.")
        messages.error(
            request,
            "Unable to resend OTP. Please try again later."
        )

    return redirect("verify_otp")


# =====================================================
# LOGIN
# =====================================================

def login_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    show_captcha = (
        request.session.get("login_failed_count", 0) >= 1
    )

    if request.method == "POST":
        email = request.POST.get("email", "").strip().lower()
        password = request.POST.get("password", "")

        if show_captcha:
            answer = request.POST.get(
                "captcha_answer", ""
            ).strip()

            expected = str(
                request.session.get("captcha_answer", "")
            )

            if not answer or answer != expected:
                messages.error(
                    request,
                    "Incorrect security answer."
                )

                return render(
                    request,
                    "core/login.html",
                    {
                        "show_captcha": True,
                        "captcha_question": request.session.get(
                            "captcha_question", ""
                        ),
                        "entered_email": email,
                    }
                )

        user = authenticate(
            request,
            username=email,
            password=password
        )

        if user is not None and user.is_active:
            login(request, user)

            request.session.pop("login_failed_count", None)
            request.session.pop("captcha_answer", None)
            request.session.pop("captcha_question", None)

            record_user_activity(
                user,
                "Login",
                "User logged in successfully."
            )

            messages.success(
                request,
                "Login successful. Welcome to Vision Guard."
            )

            return redirect("dashboard")

        failed = (
            request.session.get("login_failed_count", 0) + 1
        )

        request.session["login_failed_count"] = failed

        first = secrets.randbelow(9) + 1
        second = secrets.randbelow(9) + 1

        request.session["captcha_answer"] = str(first + second)
        request.session["captcha_question"] = (
            f"{first} + {second} = ?"
        )

        messages.error(request, "Incorrect email or password.")

        return render(
            request,
            "core/login.html",
            {
                "show_captcha": True,
                "captcha_question": request.session.get(
                    "captcha_question", ""
                ),
                "entered_email": email,
            }
        )

    return render(
        request,
        "core/login.html",
        {
            "show_captcha": show_captcha,
            "captcha_question": request.session.get(
                "captcha_question", ""
            ),
        }
    )


# =====================================================
# DASHBOARD
# =====================================================

@login_required
def dashboard(request):
    return render(request, "core/dashboard.html")


# =====================================================
# LOGOUT
# =====================================================

@login_required
def logout_view(request):
    logout(request)

    messages.success(
        request,
        "You have been logged out successfully."
    )

    return redirect("welcome")


# =====================================================
# FORGOT PASSWORD
# =====================================================

def forgot_password_view(request):
    if request.method == "POST":
        email = request.POST.get("email", "").strip().lower()

        if not email:
            messages.error(request, "Please enter your email address.")
            return redirect("forgot_password")

        user = User.objects.filter(
            email__iexact=email,
            is_active=True
        ).first()

        messages.success(
            request,
            "If an account exists for this email, a password reset link will be sent."
        )

        if user:
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = default_token_generator.make_token(user)

            reset_path = reverse(
                "reset_password",
                kwargs={
                    "uidb64": uid,
                    "token": token
                }
            )

            reset_url = request.build_absolute_uri(reset_path)

            email_message = (
                "We received a password reset request.\n\n"
                "Open this link to create a new password:\n"
                f"{reset_url}\n\n"
                "If you did not request this, ignore this email."
            )

            try:
                send_resend_email(
                    user.email,
                    "Reset your Vision Guard password",
                    email_message
                )

            except Exception:
                logger.exception("Password reset email failed through Resend.")

                messages.error(
                    request,
                    "Email service is unavailable. Please try again later."
                )

        return redirect("forgot_password")

    return render(request, "core/forgot_password.html")
# =====================================================
# RESET PASSWORD
# =====================================================

def reset_password_view(request, uidb64, token):
    try:
        uid = force_str(
            urlsafe_base64_decode(uidb64)
        )

        user = User.objects.get(
            pk=uid,
            is_active=True
        )

    except (
        TypeError,
        ValueError,
        OverflowError,
        User.DoesNotExist
    ):
        user = None

    if (
        user is None
        or not default_token_generator.check_token(user, token)
    ):
        messages.error(
            request,
            "This password reset link is invalid or expired."
        )
        return redirect("forgot_password")

    if request.method == "POST":
        password = request.POST.get("new_password", "")
        confirm_password = request.POST.get(
            "confirm_password", ""
        )

        if not password or not confirm_password:
            messages.error(
                request,
                "Please fill in both password fields."
            )

        elif password != confirm_password:
            messages.error(
                request,
                "Passwords do not match."
            )

        else:
            try:
                validate_password(password, user)

                user.set_password(password)
                user.save()

                EmailOTP.objects.filter(
                    email=user.email,
                    purpose="password_reset"
                ).delete()

                messages.success(
                    request,
                    "Password changed successfully. Please log in."
                )

                return redirect("login")

            except ValidationError as error:
                for item in error.messages:
                    messages.error(request, item)

    return render(request, "core/reset_password.html")


# =====================================================
# CAMERA UPLOAD + YOLO OBJECT DETECTION
# =====================================================

@login_required
@require_POST
@csrf_protect
def camera_upload(request):
    image = request.FILES.get("image")

    validation_error = validate_uploaded_image(image)

    if validation_error:
        return json_error(validation_error, 400)

    uploaded_image = None
    analysis = None

    try:
        uploaded_image = UploadedImage.objects.create(
            user=request.user,
            image=image,
            original_filename=os.path.basename(image.name),
            file_size=image.size
        )

        analysis = ImageAnalysisResult.objects.create(
            image=uploaded_image,
            status="processing",
            provider="Ultralytics",
            model_name="yolov8n.pt"
        )

        result = analyze_image(
            uploaded_image.image.path
        )

        detected_objects = result.get("objects", [])

        for detected in detected_objects:
            bbox = detected.get("bbox", {})

            DetectedObject.objects.create(
                analysis=analysis,
                label=detected["label"],
                confidence=detected["confidence"],
                x_min=bbox.get("x1"),
                y_min=bbox.get("y1"),
                x_max=bbox.get("x2"),
                y_max=bbox.get("y2")
            )

        analysis.description = result.get(
            "description",
            "Image analysis completed."
        )

        analysis.status = "completed"
        analysis.completed_at = timezone.now()

        analysis.save(
            update_fields=[
                "description",
                "status",
                "completed_at"
            ]
        )

        record_user_activity(
            request.user,
            "Camera Image Analysis",
            f"Analyzed {uploaded_image.original_filename}"
        )

        return JsonResponse({
            "status": "success",
            "message": "Image analyzed successfully.",
            "image_id": uploaded_image.id,
            "filename": uploaded_image.original_filename,
            "analysis_id": analysis.id,
            "analysis_status": "completed",
            "description": analysis.description,
            "objects": detected_objects,
            "total_objects": result.get(
                "total_objects",
                len(detected_objects)
            )
        })

    except Exception:
        logger.exception("Camera image analysis failed.")

        if analysis:
            analysis.status = "failed"
            analysis.error_message = "AI image analysis failed."
            analysis.completed_at = timezone.now()

            analysis.save(
                update_fields=[
                    "status",
                    "error_message",
                    "completed_at"
                ]
            )

        return json_error(
            (
                "Image was received, but AI analysis failed. "
                "Check the YOLO model installation and server terminal."
            ),
            500
        )


# =====================================================
# MOBILE TOKEN
# =====================================================

def create_mobile_token(user):
    return signing.dumps(
        {"user_id": user.id},
        salt=MOBILE_TOKEN_SALT
    )


# =====================================================
# MOBILE SIGNUP API
# =====================================================

@csrf_exempt
@require_POST
def api_signup(request):
    try:
        data = json.loads(request.body)

        name = data.get("name", "").strip()
        email = data.get("email", "").strip().lower()
        password = data.get("password", "")
        confirm_password = data.get("confirm_password", "")

        if not all([
            name,
            email,
            password,
            confirm_password
        ]):
            return json_error(
                "Please fill in all fields.",
                400
            )

        if "@" not in email or "." not in email.split("@")[-1]:
            return json_error(
                "Please enter a valid email address.",
                400
            )

        if User.objects.filter(
            username__iexact=email
        ).exists():
            return json_error(
                "Email is already registered.",
                400
            )

        if password != confirm_password:
            return json_error(
                "Passwords do not match.",
                400
            )

        validate_password(password)

        user = User.objects.create_user(
            username=email,
            email=email,
            first_name=name,
            password=password
        )

        record_user_activity(
            user,
            "Mobile Account Created",
            "Account created using mobile API."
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
        return json_error(error.messages, 400)

    except (json.JSONDecodeError, UnicodeDecodeError):
        return json_error("Invalid request data.", 400)

    except Exception:
        logger.exception("Mobile signup failed.")
        return json_error(
            "Unable to create account. Please try again.",
            500
        )


# =====================================================
# MOBILE LOGIN API
# =====================================================

@csrf_exempt
@require_POST
def api_login(request):
    try:
        data = json.loads(request.body)

        email = data.get("email", "").strip().lower()
        password = data.get("password", "")

        if not email or not password:
            return json_error(
                "Email and password are required.",
                400
            )

        user = authenticate(
            request,
            username=email,
            password=password
        )

        if user is None or not user.is_active:
            return json_error(
                "Incorrect email or password.",
                401
            )

        record_user_activity(
            user,
            "Mobile Login",
            "User logged in using mobile API."
        )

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
        return json_error("Invalid request data.", 400)

    except Exception:
        logger.exception("Mobile login failed.")
        return json_error(
            "Unable to log in. Please try again.",
            500
        )


# =====================================================
# OCR TEXT RECOGNITION
# =====================================================

@login_required
@require_POST
@csrf_protect
def ocr_upload(request):
    image = request.FILES.get("image")

    validation_error = validate_uploaded_image(image)

    if validation_error:
        return json_error(validation_error, 400)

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

        ocr_result.save(
            update_fields=[
                "extracted_text",
                "status"
            ]
        )

        record_user_activity(
            request.user,
            "OCR Text Recognition",
            f"OCR completed for {uploaded_image.original_filename}"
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
        logger.exception("OCR text recognition failed.")

        if ocr_result:
            ocr_result.status = "failed"
            ocr_result.save(
                update_fields=["status"]
            )

        return json_error(
            (
                "Unable to recognize text. "
                "Please check the image and OCR installation."
            ),
            500
        )


# =====================================================
# INTERNATIONAL CURRENCY AI
# =====================================================


@login_required
@require_POST
@csrf_protect
def currency_upload(request):

    image = request.FILES.get("image")

    validation_error = validate_uploaded_image(image)

    if validation_error:
        return json_error(validation_error, 400)

    scan = None

    try:
        scan = CurrencyScan.objects.create(
            user=request.user,
            image=image,
            status="pending",
        )

        result = analyze_currency_image(scan.image.path) or {}

        currency_code = result.get("currency_code") or ""
        currency_name = result.get("currency_name") or ""
        country = result.get("country") or ""
        denomination = result.get("denomination")
        conversion = result.get("conversion") or None

        scan.currency_code = currency_code
        scan.currency_name = currency_name
        scan.country = country

        if denomination is not None:
            scan.denomination = denomination

        if conversion:
            scan.exchange_rate = conversion.get("exchange_rate")
            scan.converted_inr = conversion.get("converted_amount")

        scan.confidence = result.get("confidence")
        scan.status = "completed"
        scan.save()

        record_user_activity(
            request.user,
            "International Currency AI",
            (
                f"Currency: {currency_code or 'Unidentified'}; "
                f"Denomination: {denomination if denomination is not None else 'Unknown'}"
            ),
        )

        return JsonResponse({
            "status": "success",
            "message": result.get(
                "message",
                "Currency analysis completed. Please verify the banknote."
            ),
            "scan_id": scan.id,

            "recognition": {
                "success": bool(result.get("success")),
                "currency_code": currency_code,
                "currency_name": currency_name,
                "country": country,
                "currency_symbol": result.get("currency_symbol", ""),
                "denomination": (
                    str(denomination)
                    if denomination is not None else None
                ),
                "confidence": result.get("confidence"),
            },

            "conversion": conversion,

            "exchange_rate": (
                conversion.get("exchange_rate")
                if conversion else None
            ),

            "converted_amount_inr": (
                conversion.get("converted_amount")
                if conversion else None
            ),

            "rate_date": (
                conversion.get("rate_date")
                if conversion else None
            ),

            "ocr_text": result.get("ocr_text", ""),
            "verification_required": True,
            "recognition_method": "OCR-based currency estimation",
        })

    except Exception:
        logger.exception("Currency image upload failed.")

        if scan:
            scan.status = "failed"
            scan.save(update_fields=["status"])

        return json_error(
            "Currency analysis failed. Please check the image, OCR and exchange-rate service.",
            500,
        )
