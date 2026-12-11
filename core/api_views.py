
from django.shortcuts import get_object_or_404

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated

from .models import UserProfile, EmergencyContact
from .serializers import (
    UserProfileSerializer,
    EmergencyContactSerializer,
)


class AccessibilitySettingsAPI(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        profile, created = UserProfile.objects.get_or_create(
            user=request.user
        )

        serializer = UserProfileSerializer(profile)

        return Response({
            "success": True,
            "settings": serializer.data
        })

    def put(self, request):
        profile, created = UserProfile.objects.get_or_create(
            user=request.user
        )

        serializer = UserProfileSerializer(
            profile,
            data=request.data,
            partial=True
        )

        if serializer.is_valid():
            serializer.save()

            return Response({
                "success": True,
                "message": "Accessibility settings updated.",
                "settings": serializer.data
            })

        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST
        )


class EmergencyContactListAPI(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        contacts = EmergencyContact.objects.filter(
            user=request.user
        ).order_by("-is_primary", "-created_at")

        serializer = EmergencyContactSerializer(
            contacts,
            many=True
        )

        return Response({
            "success": True,
            "contacts": serializer.data
        })

    def post(self, request):
        serializer = EmergencyContactSerializer(
            data=request.data
        )

        if serializer.is_valid():
            serializer.save(user=request.user)

            return Response({
                "success": True,
                "message": "Emergency contact added.",
                "contact": serializer.data
            }, status=status.HTTP_201_CREATED)

        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST
        )


class EmergencyContactDetailAPI(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, contact_id):
        contact = get_object_or_404(
            EmergencyContact,
            id=contact_id,
            user=request.user
        )

        serializer = EmergencyContactSerializer(contact)

        return Response({
            "success": True,
            "contact": serializer.data
        })

    def put(self, request, contact_id):
        contact = get_object_or_404(
            EmergencyContact,
            id=contact_id,
            user=request.user
        )

        serializer = EmergencyContactSerializer(
            contact,
            data=request.data,
            partial=True
        )

        if serializer.is_valid():
            serializer.save(user=request.user)

            return Response({
                "success": True,
                "message": "Emergency contact updated.",
                "contact": serializer.data
            })

        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST
        )

    def patch(self, request, contact_id):
        return self.put(request, contact_id)

    def delete(self, request, contact_id):
        contact = get_object_or_404(
            EmergencyContact,
            id=contact_id,
            user=request.user
        )

        contact.delete()

        return Response({
            "success": True,
            "message": "Emergency contact deleted."
        }, status=status.HTTP_200_OK)
