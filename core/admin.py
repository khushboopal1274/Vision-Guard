
from django.contrib import admin
from .models import (
    UserProfile,
    UploadedImage,
    ImageAnalysisResult,
    DetectedObject,
    OCRResult,
    UserActivity,
)


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "phone_number", "accessibility_mode", "created_at")
    search_fields = ("user__username", "user__email", "phone_number")


@admin.register(UploadedImage)
class UploadedImageAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "original_filename", "file_size", "uploaded_at")
    search_fields = ("user__username", "original_filename")
    list_filter = ("uploaded_at",)


@admin.register(ImageAnalysisResult)
class ImageAnalysisResultAdmin(admin.ModelAdmin):
    list_display = ("id", "image", "status", "provider", "model_name", "created_at")
    list_filter = ("status", "provider", "created_at")
    search_fields = ("description", "provider", "model_name")


@admin.register(DetectedObject)
class DetectedObjectAdmin(admin.ModelAdmin):
    list_display = ("id", "label", "confidence", "analysis")
    search_fields = ("label",)


@admin.register(OCRResult)
class OCRResultAdmin(admin.ModelAdmin):
    list_display = ("id", "image", "language", "status", "created_at")
    list_filter = ("status", "language", "created_at")
    search_fields = ("extracted_text",)


@admin.register(UserActivity)
class UserActivityAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "action", "created_at")
    list_filter = ("action", "created_at")
    search_fields = ("user__username", "action", "details")
