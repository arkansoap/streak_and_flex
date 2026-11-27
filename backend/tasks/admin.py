"""Admin Django : secours pour corriger une donnée à la main, pas l'interface du quotidien."""

from django.contrib import admin

from .models import Task


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ("title", "contract", "important", "due_date", "done_at", "send_to_google")
    list_filter = ("important", "send_to_google")
    search_fields = ("title",)
