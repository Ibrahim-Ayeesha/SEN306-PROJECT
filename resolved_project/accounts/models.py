from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models


class CustomUserManager(UserManager):
    """Ensures `python manage.py createsuperuser` produces a SuperAdmin
    (role='admin') account rather than the default student role, so the
    very first account in a fresh deployment can manage staff/departments."""

    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault("role", self.model.Role.ADMIN)
        return super().create_superuser(username, email, password, **extra_fields)


class User(AbstractUser):
    """Custom user with a role flag. Email is required and unique so it can
    be used as an alternate login identifier alongside the username."""

    class Role(models.TextChoices):
        STUDENT = "student", "Student"
        STAFF = "staff", "Department Staff"
        ADMIN = "admin", "SuperAdmin"

    role = models.CharField(max_length=10, choices=Role.choices, default=Role.STUDENT)
    email = models.EmailField(unique=True)

    objects = CustomUserManager()

    def __str__(self):
        return self.get_full_name() or self.username

    @property
    def initials(self):
        first = (self.first_name or "")[:1]
        last = (self.last_name or "")[:1]
        initials = (first + last).upper()
        return initials or (self.username[:2].upper() if self.username else "U")


class Department(models.Model):
    """A campus department that complaints can be routed to (IT, Hostel, etc)."""

    name = models.CharField(max_length=100, unique=True)
    icon = models.CharField(max_length=50, default="ti-building")
    color = models.CharField(max_length=20, default="#4f6ef7")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class StudentProfile(models.Model):
    """Extra registration details captured for student accounts.

    Staff and admins handling complaints never see this profile directly —
    complaint serializers deliberately omit it for staff users to preserve
    student anonymity, per the product's anonymity guarantee.
    """

    LEVEL_CHOICES = [
        ("100 Level", "100 Level"),
        ("200 Level", "200 Level"),
        ("300 Level", "300 Level"),
        ("400 Level", "400 Level"),
        ("500 Level", "500 Level"),
        ("Postgraduate", "Postgraduate"),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="student_profile")
    student_id = models.CharField(max_length=50, unique=True)
    faculty = models.CharField(max_length=100)
    academic_department = models.CharField(max_length=100)
    level = models.CharField(max_length=20, choices=LEVEL_CHOICES)

    def __str__(self):
        return f"{self.user.get_full_name()} ({self.student_id})"


class StaffProfile(models.Model):
    """Links a staff user to the single department they handle complaints for."""

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="staff_profile")
    department = models.ForeignKey(
        Department, on_delete=models.SET_NULL, null=True, related_name="staff_members"
    )

    def __str__(self):
        dept = self.department.name if self.department else "Unassigned"
        return f"{self.user.get_full_name()} — {dept}"
