from django.contrib.auth import get_user_model
from rest_framework import generics, status
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from .models import Department
from .permissions import IsAdmin
from .serializers import (
    DepartmentCreateSerializer,
    DepartmentSerializer,
    LoginSerializer,
    RegisterSerializer,
    StaffCreateSerializer,
    StaffUpdateSerializer,
    StaffUserSerializer,
    UserMeSerializer,
)

User = get_user_model()


def _tokens_for_user(user):
    refresh = RefreshToken.for_user(user)
    return {"access": str(refresh.access_token), "refresh": str(refresh)}


class RegisterView(generics.CreateAPIView):
    """POST /api/auth/register/ — student self-registration."""

    permission_classes = [AllowAny]
    serializer_class = RegisterSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        tokens = _tokens_for_user(user)
        return Response(
            {**tokens, "user": UserMeSerializer(user).data},
            status=status.HTTP_201_CREATED,
        )


class LoginView(APIView):
    """POST /api/auth/login/ — accepts {identifier, password}."""

    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        tokens = _tokens_for_user(user)
        return Response({**tokens, "user": UserMeSerializer(user).data})


class LogoutView(APIView):
    """POST /api/auth/logout/ — blacklists the supplied refresh token."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        refresh = request.data.get("refresh")
        if refresh:
            try:
                RefreshToken(refresh).blacklist()
            except TokenError:
                pass
        return Response(status=status.HTTP_205_RESET_CONTENT)


class MeView(generics.RetrieveAPIView):
    """GET /api/auth/me/ — the currently authenticated user's profile."""

    permission_classes = [IsAuthenticated]
    serializer_class = UserMeSerializer

    def get_object(self):
        return self.request.user


# ── Departments ───────────────────────────────────────────────────────────
class DepartmentListCreateView(generics.ListCreateAPIView):
    """GET: list departments (any authenticated user).
    POST: create a department (SuperAdmin only)."""

    queryset = Department.objects.all()

    def get_serializer_class(self):
        return DepartmentCreateSerializer if self.request.method == "POST" else DepartmentSerializer

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAdmin()]
        return [IsAuthenticated()]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        department = serializer.save()
        return Response(DepartmentSerializer(department).data, status=status.HTTP_201_CREATED)


class DepartmentDetailView(generics.RetrieveUpdateDestroyAPIView):
    queryset = Department.objects.all()
    serializer_class = DepartmentCreateSerializer
    permission_classes = [IsAdmin]

    def update(self, request, *args, **kwargs):
        response = super().update(request, *args, **kwargs)
        return Response(DepartmentSerializer(self.get_object()).data)


# ── Staff / admin user management ────────────────────────────────────────
class UserListCreateView(generics.ListCreateAPIView):
    """GET: list staff + admin accounts (SuperAdmin only).
    POST: create a new staff account (SuperAdmin only)."""

    permission_classes = [IsAdmin]

    def get_queryset(self):
        return User.objects.filter(role__in=["staff", "admin"]).order_by("-date_joined")

    def get_serializer_class(self):
        return StaffCreateSerializer if self.request.method == "POST" else StaffUserSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(StaffUserSerializer(user).data, status=status.HTTP_201_CREATED)


class UserDetailView(generics.RetrieveUpdateAPIView):
    """GET/PATCH a single staff/admin account (SuperAdmin only)."""

    permission_classes = [IsAdmin]

    def get_queryset(self):
        return User.objects.filter(role__in=["staff", "admin"])

    def get_serializer_class(self):
        return StaffUpdateSerializer if self.request.method in ("PATCH", "PUT") else StaffUserSerializer

    def get_object(self):
        try:
            return self.get_queryset().get(pk=self.kwargs["pk"])
        except User.DoesNotExist as exc:
            raise NotFound("User not found.") from exc

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(StaffUserSerializer(user).data)
