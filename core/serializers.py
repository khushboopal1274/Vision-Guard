
import re
from rest_framework import serializers
from .models import UserProfile, EmergencyContact


class UserProfileSerializer(serializers.ModelSerializer):

    class Meta:
        model = UserProfile
        fields = [
            "preferred_language",
            "speech_rate",
            "text_scale",
            "high_contrast",
            "voice_output",
        ]


class EmergencyContactSerializer(serializers.ModelSerializer):

    class Meta:
        model = EmergencyContact
        fields = [
            "id",
            "name",
            "phone_number",
            "relationship",
            "is_primary",
            "created_at",
        ]

        read_only_fields = ["id", "created_at"]

    def validate_name(self, value):
        if not value.strip():
            raise serializers.ValidationError(
                "Contact name cannot be empty."
            )
        return value.strip()

    def validate_phone_number(self, value):
        phone = re.sub(r"[\s\-()]", "", value)

        if not re.fullmatch(r"\+?[0-9]{10,15}", phone):
            raise serializers.ValidationError(
                "Enter a valid phone number with 10 to 15 digits."
            )

        return phone

    def validate_relationship(self, value):
        return value.strip()
