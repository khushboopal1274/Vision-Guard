
from django.urls import path
from . import views

urlpatterns = [
    # Website pages
    path("", views.welcome, name="welcome"),
    path("signup/", views.signup_view, name="signup"),
    path("login/", views.login_view, name="login"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("logout/", views.logout_view, name="logout"),

    # Camera and AI image detection
    path(
        "api/camera/upload/",
        views.camera_upload,
        name="camera_upload"
    ),

    # OCR text recognition
    path(
        "api/ocr/upload/",
        views.ocr_upload,
        name="ocr_upload"
    ),

    # Mobile APIs
    path(
        "api/signup/",
        views.api_signup,
        name="api_signup"
    ),
    path(
        "api/login/",
        views.api_login,
        name="api_login"
    ),
]
