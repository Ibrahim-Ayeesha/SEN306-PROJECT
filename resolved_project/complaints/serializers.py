from rest_framework import serializers

from accounts.models import Department

from .models import Complaint, ComplaintNote


class ComplaintSerializer(serializers.ModelSerializer):
    """Read serializer used for both list and detail views.

    `student_name` is only populated for the SuperAdmin or for the student
    who filed the complaint — department staff never see who filed it,
    preserving the anonymity guarantee shown in the UI.
    """

    department = serializers.CharField(source="department.name", read_only=True)
    department_id = serializers.PrimaryKeyRelatedField(source="department", read_only=True)
    student_name = serializers.SerializerMethodField()
    notes_count = serializers.SerializerMethodField()

    class Meta:
        model = Complaint
        fields = [
            "id", "reference", "subject", "description", "department", "department_id",
            "status", "priority", "created_at", "updated_at", "resolved_at",
            "student_name", "notes_count",
        ]
        read_only_fields = fields

    def get_student_name(self, obj):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated:
            return None
        if user.role == "admin" or obj.student_id == user.id:
            return obj.student.get_full_name() or obj.student.username
        return None

    def get_notes_count(self, obj):
        return obj.notes.count()


class ComplaintCreateSerializer(serializers.ModelSerializer):
    department_id = serializers.PrimaryKeyRelatedField(
        queryset=Department.objects.all(), source="department"
    )

    class Meta:
        model = Complaint
        fields = ["id", "reference", "subject", "department_id", "description", "status", "priority", "created_at"]
        read_only_fields = ["id", "reference", "status", "priority", "created_at"]

    def validate_subject(self, value):
        if len(value.strip()) < 3:
            raise serializers.ValidationError("Subject is too short.")
        return value

    def validate_description(self, value):
        if len(value.strip()) < 30:
            raise serializers.ValidationError("Description must be at least 30 characters.")
        return value


class StatusUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Complaint.Status.choices)


class ComplaintNoteSerializer(serializers.ModelSerializer):
    author_name = serializers.SerializerMethodField()

    class Meta:
        model = ComplaintNote
        fields = ["id", "note", "author_name", "created_at"]
        read_only_fields = ["id", "author_name", "created_at"]

    def get_author_name(self, obj):
        return obj.author.get_full_name() or obj.author.username

    def validate_note(self, value):
        if len(value.strip()) < 2:
            raise serializers.ValidationError("Note can't be empty.")
        return value
