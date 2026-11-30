"""Admin Django : secours pour corriger une donnée à la main, pas l'interface du quotidien."""

from django.contrib import admin

from .models import Benchmarks, Plan, Race, Session, Template, Week


@admin.register(Plan)
class PlanAdmin(admin.ModelAdmin):
    list_display = ("title", "race_kind", "race_date", "start_date", "archived_at")


@admin.register(Week)
class WeekAdmin(admin.ModelAdmin):
    list_display = ("plan", "number", "monday", "phase", "light")


@admin.register(Session)
class SessionAdmin(admin.ModelAdmin):
    list_display = ("date", "title", "sport", "duration", "hard", "result")
    list_filter = ("sport", "result")


@admin.register(Template)
class TemplateAdmin(admin.ModelAdmin):
    list_display = ("title", "role", "origin", "edited", "usage")
    list_filter = ("role", "usage")


@admin.register(Race)
class RaceAdmin(admin.ModelAdmin):
    list_display = ("date", "name", "form", "status", "weight")
    list_filter = ("status", "discipline")


admin.site.register(Benchmarks)
