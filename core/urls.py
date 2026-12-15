
from django.urls import path
from . import views

urlpatterns = [
    # Website pages
    path("", views.welcome, name="welcome"),
    path("signup/", views.signup_view, name="signup"),
    path("login/", views.login_view, name="login"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("logout/", views.logout_view, name="logout"),

    # Password recovery
    path(
        "forgot-password/",
        views.forgot_password_view,
        name="forgot_password",
    ),
    path(
        "reset-password/<uidb64>/<token>/",
        views.reset_password_view,
        name="reset_password",
    ),

    # Image and AI APIs
    path(
        "api/camera/upload/",
        views.camera_upload,
        name="camera_upload",
    ),
    path(
        "api/camera/live-analyze/",
        views.camera_live_analyze,
        name="camera_live_analyze",
    ),
    path(
        "api/ocr/upload/",
        views.ocr_upload,
        name="ocr_upload",
    ),
    path(
        "api/currency/upload/",
        views.currency_upload,
        name="currency_upload",
    ),

    # Mobile authentication APIs
    path(
        "api/signup/",
        views.api_signup,
        name="api_signup",
    ),
    path(
        "api/login/",
        views.api_login,
        name="api_login",
    ),
]
