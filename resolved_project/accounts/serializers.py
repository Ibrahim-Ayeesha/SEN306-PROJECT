from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .models import Department, StaffProfile, StudentProfile

User = get_user_model()


# ── Auth ──────────────────────────────────────────────────────────────────
class RegisterSerializer(serializers.Serializer):
    """Public self-registration — always creates a STUDENT account."""

    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150)
    student_id = serializers.CharField(max_length=50)
    faculty = serializers.CharField(max_length=100)
    academic_department = serializers.CharField(max_length=100)
    level = serializers.ChoiceField(choices=StudentProfile.LEVEL_CHOICES)
    email = serializers.EmailField()
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, min_length=8)
    password_confirm = serializers.CharField(write_only=True)

    def validate_username(self, value):
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError("This username is already taken.")
        return value

    def validate_email(self, value):
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("This email is already registered.")
        return value

    def validate_student_id(self, value):
        if StudentProfile.objects.filter(student_id__iexact=value).exists():
            raise serializers.ValidationError("This  Number is already registered.")
        return value

    def validate(self, attrs):
        if attrs["password"] != attrs["password_confirm"]:
            raise serializers.ValidationError({"password_confirm": "Passwords do not match."})
        try:
            validate_password(attrs["password"])
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": list(exc.messages)}) from exc
        return attrs

    def create(self, validated_data):
        validated_data.pop("password_confirm")
        password = validated_data.pop("password")
        student_id = validated_data.pop("student_id")
        faculty = validated_data.pop("faculty")
        academic_department = validated_data.pop("academic_department")
        level = validated_data.pop("level")

        user = User.objects.create_user(
            username=validated_data["username"],
            email=validated_data["email"],
            first_name=validated_data["first_name"],
            last_name=validated_data["last_name"],
            password=password,
            role=User.Role.STUDENT,
        )
        StudentProfile.objects.create(
            user=user,
            student_id=student_id,
            faculty=faculty,
            academic_department=academic_department,
            level=level,
        )
        return user


class LoginSerializer(serializers.Serializer):
    """Accepts username, email, OR  NO. as the 'identifier'."""

    identifier = serializers.CharField()
    password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        identifier = attrs.get("identifier", "").strip()
        password = attrs.get("password")

        user_obj = (
            User.objects.filter(username__iexact=identifier).first()
            or User.objects.filter(email__iexact=identifier).first()
            or User.objects.filter(student_profile__student_id__iexact=identifier).first()
        )
        if user_obj is None:
            raise serializers.ValidationError("No account found with that email, username, or Matric NO.")
        if not user_obj.is_active:
            raise serializers.ValidationError("This account has been deactivated. Contact an administrator.")

        user = authenticate(username=user_obj.username, password=password)
        if user is None:
            raise serializers.ValidationError("Incorrect password.")

        attrs["user"] = user
        return attrs


class UserMeSerializer(serializers.ModelSerializer):
    name = serializers.SerializerMethodField()
    department = serializers.SerializerMethodField()
    department_id = serializers.SerializerMethodField()
    student_id = serializers.SerializerMethodField()
    tag = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id", "username", "email", "first_name", "last_name", "name",
            "role", "initials", "department", "department_id", "student_id", "tag",
        ]

    def get_name(self, obj):
        return obj.get_full_name() or obj.username

    def get_department(self, obj):
        if obj.role == "staff" and hasattr(obj, "staff_profile") and obj.staff_profile.department:
            return obj.staff_profile.department.name
        return None

    def get_department_id(self, obj):
        if obj.role == "staff" and hasattr(obj, "staff_profile") and obj.staff_profile.department:
            return obj.staff_profile.department.id
        return None

    def get_student_id(self, obj):
        if obj.role == "student" and hasattr(obj, "student_profile"):
            return obj.student_profile.student_id
        return None

    def get_tag(self, obj):
        if obj.role == "student" and hasattr(obj, "student_profile"):
            return f"Student · {obj.student_profile.student_id}"
        if obj.role == "staff" and hasattr(obj, "staff_profile") and obj.staff_profile.department:
            return f"{obj.staff_profile.department.name} Staff"
        if obj.role == "admin":
            return "SuperAdmin"
        return obj.get_role_display()


# ── Departments ───────────────────────────────────────────────────────────
class DepartmentSerializer(serializers.ModelSerializer):
    staff_count = serializers.SerializerMethodField()
    complaints_count = serializers.SerializerMethodField()
    open_count = serializers.SerializerMethodField()

    class Meta:
        model = Department
        fields = ["id", "name", "icon", "color", "staff_count", "complaints_count", "open_count"]

    def get_staff_count(self, obj):
        return obj.staff_members.filter(user__is_active=True).count()

    def get_complaints_count(self, obj):
        return obj.complaints.count()

    def get_open_count(self, obj):
        return obj.complaints.filter(status__in=["open", "in_progress"]).count()


class DepartmentCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Department
        fields = ["id", "name", "icon", "color"]

    def validate_name(self, value):
        if Department.objects.filter(name__iexact=value).exists():
            raise serializers.ValidationError("A department with this name already exists.")
        return value


# ── Staff/admin user management ──────────────────────────────────────────
class StaffUserSerializer(serializers.ModelSerializer):
    name = serializers.SerializerMethodField()
    department = serializers.SerializerMethodField()
    department_id = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "name", "email", "role", "department", "department_id", "is_active", "date_joined"]

    def get_name(self, obj):
        return obj.get_full_name() or obj.username

    def get_department(self, obj):
        if obj.role == "staff" and hasattr(obj, "staff_profile") and obj.staff_profile.department:
            return obj.staff_profile.department.name
        return None

    def get_department_id(self, obj):
        if obj.role == "staff" and hasattr(obj, "staff_profile") and obj.staff_profile.department:
            return obj.staff_profile.department.id
        return None


class StaffCreateSerializer(serializers.Serializer):
    """Used by a SuperAdmin to create a new department staff account."""

    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, min_length=8)
    department_id = serializers.PrimaryKeyRelatedField(
        queryset=Department.objects.all(), source="department"
    )

    def validate_username(self, value):
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError("This username is already taken.")
        return value

    def validate_email(self, value):
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("This email is already registered.")
        return value

    def validate_password(self, value):
        try:
            validate_password(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(list(exc.messages)) from exc
        return value

    def create(self, validated_data):
        department = validated_data.pop("department")
        password = validated_data.pop("password")
        user = User.objects.create_user(
            username=validated_data["username"],
            email=validated_data["email"],
            first_name=validated_data["first_name"],
            last_name=validated_data["last_name"],
            password=password,
            role=User.Role.STAFF,
        )
        StaffProfile.objects.create(user=user, department=department)
        return user


class StaffUpdateSerializer(serializers.Serializer):
    """Used by a SuperAdmin to edit or (de)activate a staff account."""

    first_name = serializers.CharField(max_length=150, required=False)
    last_name = serializers.CharField(max_length=150, required=False)
    is_active = serializers.BooleanField(required=False)
    department_id = serializers.PrimaryKeyRelatedField(
        queryset=Department.objects.all(), source="department", required=False
    )

    def update(self, instance, validated_data):
        department = validated_data.pop("department", None)
        for attr in ("first_name", "last_name", "is_active"):
            if attr in validated_data:
                setattr(instance, attr, validated_data[attr])
        instance.save()
        if department is not None:
            StaffProfile.objects.update_or_create(user=instance, defaults={"department": department})
        return instance
