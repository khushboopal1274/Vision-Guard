
from django.contrib import admin

from .models import (
    UserProfile,
    UploadedImage,
    ImageAnalysisResult,
    DetectedObject,
    OCRResult,
    UserActivity,
    EmergencyContact,
    EmailOTP,
)


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "preferred_language",
        "accessibility_mode",
        "high_contrast",
    )
    search_fields = ("user__username", "user__email")


@admin.register(UploadedImage)
class UploadedImageAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "user",
        "original_filename",
        "file_size",
        "uploaded_at",
    )
    list_filter = ("uploaded_at",)
    search_fields = (
        "original_filename",
        "user__username",
        "user__email",
    )


@admin.register(ImageAnalysisResult)
class ImageAnalysisResultAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "image",
        "status",
        "provider",
        "model_name",
        "created_at",
    )
    list_filter = ("status", "provider", "created_at")


@admin.register(DetectedObject)
class DetectedObjectAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "analysis",
        "label",
        "confidence",
    )
    search_fields = ("label",)


@admin.register(OCRResult)
class OCRResultAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "image",
        "language",
        "status",
        "created_at",
    )
    list_filter = ("status", "language")


@admin.register(UserActivity)
class UserActivityAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "user",
        "action",
        "created_at",
    )
    list_filter = ("action", "created_at")
    search_fields = ("user__username", "action", "details")


@admin.register(EmergencyContact)
class EmergencyContactAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "user",
        "name",
        "phone_number",
        "relationship",
        "is_primary",
    )
    search_fields = ("user__username", "name", "phone_number")


@admin.register(EmailOTP)
class EmailOTPAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "email",
        "purpose",
        "expires_at",
        "attempts",
        "created_at",
    )
    list_filter = ("purpose", "created_at")
    search_fields = ("email",)
    readonly_fields = (
        "email",
        "purpose",
        "code_hash",
        "expires_at",
        "attempts",
        "created_at",
    )
