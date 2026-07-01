from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db.models import Count
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Department
from accounts.permissions import IsAdmin, IsStaffOrAdmin, IsStudent

from .models import Complaint
from .serializers import (
    ComplaintCreateSerializer,
    ComplaintNoteSerializer,
    ComplaintSerializer,
    StatusUpdateSerializer,
)

User = get_user_model()


def accessible_complaints(user):
    """Return the queryset of complaints a given user is allowed to see."""
    if user.role == "admin":
        return Complaint.objects.all()
    if user.role == "staff":
        dept_id = getattr(getattr(user, "staff_profile", None), "department_id", None)
        if not dept_id:
            return Complaint.objects.none()
        return Complaint.objects.filter(department_id=dept_id)
    return Complaint.objects.filter(student=user)


def get_complaint_or_404(user, pk):
    try:
        complaint = accessible_complaints(user).get(pk=pk)
    except Complaint.DoesNotExist as exc:
        raise NotFound("Complaint not found.") from exc
    return complaint


class ComplaintListCreateView(generics.ListCreateAPIView):
    """GET: role-scoped complaint list (supports ?status=&department=).
    POST: file a new complaint (students only)."""

    permission_classes = [IsAuthenticated]

    def get_serializer_class(self):
        return ComplaintCreateSerializer if self.request.method == "POST" else ComplaintSerializer

    def get_serializer_context(self):
        return {"request": self.request}

    def get_queryset(self):
        qs = accessible_complaints(self.request.user)
        status_param = self.request.query_params.get("status")
        department_param = self.request.query_params.get("department")
        if status_param and status_param.lower() != "all":
            qs = qs.filter(status=status_param.lower().replace(" ", "_"))
        if department_param and department_param.lower() != "all":
            qs = qs.filter(department_id=department_param)
        return qs

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), IsStudent()]
        return [IsAuthenticated()]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        complaint = serializer.save(student=request.user)
        return Response(
            ComplaintSerializer(complaint, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class ComplaintDetailView(generics.RetrieveAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = ComplaintSerializer

    def get_serializer_context(self):
        return {"request": self.request}

    def get_object(self):
        return get_complaint_or_404(self.request.user, self.kwargs["pk"])


class ComplaintStatusUpdateView(APIView):
    """PATCH /api/complaints/<id>/status/ — staff/admin only."""

    permission_classes = [IsAuthenticated, IsStaffOrAdmin]

    def patch(self, request, pk):
        complaint = get_complaint_or_404(request.user, pk)
        serializer = StatusUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        complaint.apply_status(serializer.validated_data["status"], changed_by=request.user)
        return Response(ComplaintSerializer(complaint, context={"request": request}).data)


class ComplaintNoteListCreateView(generics.ListCreateAPIView):
    """GET/POST internal notes on a complaint — staff/admin only, never shown to students."""

    permission_classes = [IsAuthenticated, IsStaffOrAdmin]
    serializer_class = ComplaintNoteSerializer

    def get_complaint(self):
        return get_complaint_or_404(self.request.user, self.kwargs["pk"])

    def get_queryset(self):
        return self.get_complaint().notes.all()

    def create(self, request, *args, **kwargs):
        complaint = self.get_complaint()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        note = serializer.save(complaint=complaint, author=request.user)
        return Response(ComplaintNoteSerializer(note).data, status=status.HTTP_201_CREATED)


# ── Dashboards ────────────────────────────────────────────────────────────
class StudentDashboardStatsView(APIView):
    permission_classes = [IsAuthenticated, IsStudent]

    def get(self, request):
        qs = Complaint.objects.filter(student=request.user)
        month_start = timezone.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        resolved = qs.filter(status=Complaint.Status.RESOLVED)
        avg_days = None
        durations = [
            (c.resolved_at - c.created_at).days for c in resolved if c.resolved_at
        ]
        if durations:
            avg_days = round(sum(durations) / len(durations), 1)
        return Response({
            "total_filed": qs.count(),
            "filed_this_month": qs.filter(created_at__gte=month_start).count(),
            "in_progress": qs.filter(status=Complaint.Status.IN_PROGRESS).count(),
            "resolved": resolved.count(),
            "avg_resolution_days": avg_days,
            "open": qs.filter(status=Complaint.Status.OPEN).count(),
        })


class StaffDashboardStatsView(APIView):
    permission_classes = [IsAuthenticated, IsStaffOrAdmin]

    def get(self, request):
        if request.user.role == "admin":
            raise PermissionDenied("Admins should use the admin dashboard endpoint.")
        dept_id = getattr(getattr(request.user, "staff_profile", None), "department_id", None)
        qs = Complaint.objects.filter(department_id=dept_id) if dept_id else Complaint.objects.none()
        week_ago = timezone.now() - timedelta(days=7)
        in_progress_qs = qs.filter(status=Complaint.Status.IN_PROGRESS)
        avg_open_days = None
        open_ages = [
            (timezone.now() - c.created_at).days
            for c in qs.filter(status__in=[Complaint.Status.OPEN, Complaint.Status.IN_PROGRESS])
        ]
        if open_ages:
            avg_open_days = round(sum(open_ages) / len(open_ages), 1)
        return Response({
            "assigned_total": qs.count(),
            "unreviewed": qs.filter(status=Complaint.Status.OPEN).count(),
            "in_progress": in_progress_qs.count(),
            "avg_open_days": avg_open_days,
            "resolved_this_week": qs.filter(
                status=Complaint.Status.RESOLVED, resolved_at__gte=week_ago
            ).count(),
        })


class AdminDashboardStatsView(APIView):
    permission_classes = [IsAuthenticated, IsAdmin]

    def get(self, request):
        qs = Complaint.objects.all()
        month_start = timezone.now() - timedelta(days=30)
        overdue_cutoff = timezone.now() - timedelta(days=7)

        resolved = qs.filter(status=Complaint.Status.RESOLVED, resolved_at__isnull=False)
        avg_resolution_days = None
        durations = [(c.resolved_at - c.created_at).days for c in resolved]
        if durations:
            avg_resolution_days = round(sum(durations) / len(durations), 1)

        by_department = list(
            qs.values("department__name").annotate(total=Count("id")).order_by("-total")
        )
        status_breakdown = {
            row["status"]: row["total"]
            for row in qs.values("status").annotate(total=Count("id"))
        }

        return Response({
            "total_complaints": qs.count(),
            "filed_last_30_days": qs.filter(created_at__gte=month_start).count(),
            "avg_resolution_days": avg_resolution_days,
            "overdue": qs.filter(
                status__in=[Complaint.Status.OPEN, Complaint.Status.IN_PROGRESS],
                created_at__lte=overdue_cutoff,
            ).count(),
            "registered_students": User.objects.filter(role="student").count(),
            "by_department": [
                {"department": row["department__name"], "total": row["total"]} for row in by_department
            ],
            "status_breakdown": {
                "open": status_breakdown.get(Complaint.Status.OPEN, 0),
                "in_progress": status_breakdown.get(Complaint.Status.IN_PROGRESS, 0),
                "resolved": status_breakdown.get(Complaint.Status.RESOLVED, 0),
                "closed": status_breakdown.get(Complaint.Status.CLOSED, 0),
            },
        })
