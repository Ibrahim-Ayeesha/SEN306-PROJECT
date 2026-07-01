from django.urls import path

from . import views

urlpatterns = [
    path("complaints/", views.ComplaintListCreateView.as_view(), name="complaint-list"),
    path("complaints/<int:pk>/", views.ComplaintDetailView.as_view(), name="complaint-detail"),
    path("complaints/<int:pk>/status/", views.ComplaintStatusUpdateView.as_view(), name="complaint-status"),
    path("complaints/<int:pk>/notes/", views.ComplaintNoteListCreateView.as_view(), name="complaint-notes"),
    path("dashboard/student/", views.StudentDashboardStatsView.as_view(), name="dashboard-student"),
    path("dashboard/staff/", views.StaffDashboardStatsView.as_view(), name="dashboard-staff"),
    path("dashboard/admin/", views.AdminDashboardStatsView.as_view(), name="dashboard-admin"),
]
