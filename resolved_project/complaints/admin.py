from django.contrib import admin

from .models import Complaint, ComplaintNote, StatusChange


class ComplaintNoteInline(admin.TabularInline):
    model = ComplaintNote
    extra = 0
    readonly_fields = ("author", "created_at")


@admin.register(Complaint)
class ComplaintAdmin(admin.ModelAdmin):
    list_display = ("reference", "subject", "department", "status", "priority", "created_at")
    list_filter = ("status", "priority", "department")
    search_fields = ("reference", "subject", "description")
    readonly_fields = ("reference", "created_at", "updated_at")
    inlines = [ComplaintNoteInline]


@admin.register(StatusChange)
class StatusChangeAdmin(admin.ModelAdmin):
    list_display = ("complaint", "old_status", "new_status", "changed_by", "changed_at")
    readonly_fields = ("complaint", "old_status", "new_status", "changed_by", "changed_at")
