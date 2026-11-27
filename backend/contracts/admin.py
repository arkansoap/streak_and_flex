"""Admin Django : secours pour corriger une donnée à la main, pas l'interface du quotidien."""

from django.contrib import admin

from .models import Amendment, Attempt, Contract, JournalEntry, Milestone


class AttemptInline(admin.StackedInline):
    model = Attempt
    extra = 0


@admin.register(Contract)
class ContractAdmin(admin.ModelAdmin):
    list_display = ("title", "kind", "archived_at", "created_at")
    list_filter = ("kind", "archived_at")
    search_fields = ("title",)
    inlines = [AttemptInline]


admin.site.register([Amendment, Milestone, JournalEntry])
