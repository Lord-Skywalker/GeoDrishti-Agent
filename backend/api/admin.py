from django.contrib import admin
from .models import ErosionData

# This tells Django to put our new table inside the Admin dashboard
admin.site.register(ErosionData)

from django import forms
from django.utils import timezone
from django.utils.html import format_html
from django.db import transaction
import base64
from .models import FloodReport, FieldModel
from .field_training import prior_stage, rebuild


class Review(forms.ModelForm):
    class Meta:
        model = FloodReport
        fields = ("status", "review_note", "follow_up", "responsible_team", "action_note")
        help_texts = {
            "review_note": "Check original location, time, water depth, duplicate reports and photo consistency. Confirm manual coordinates independently. Explain your decision."
        }

    def clean(self):
        values = super().clean()
        if values.get("status") != "pending" and not values.get("review_note"):
            self.add_error("review_note", "Document the evidence before deciding.")
        if values.get("follow_up"):
            if values.get("status") != "verified":
                self.add_error("follow_up", "Verify the observation before assigning follow-up.")
            if not values.get("responsible_team"):
                self.add_error("responsible_team", "Record the team responsible.")
            if not values.get("action_note"):
                self.add_error("action_note", "Describe the next action or the closure outcome.")
        return values


@admin.register(FloodReport)
class ReportAdmin(admin.ModelAdmin):
    form = Review
    list_display = (
        "place",
        "observed_at",
        "depth_cm",
        "status",
        "work_status",
        "responsible_team",
        "action_updated",
    )
    list_filter = ("status", "follow_up", "responsible_team", "location_method")
    search_fields = ("place", "receipt")
    readonly_fields = (
        "receipt",
        "place",
        "latitude",
        "longitude",
        "accuracy_m",
        "location_method",
        "observed_at",
        "submitted_at",
        "depth_cm",
        "notes",
        "evidence",
        "action_updated",
        "reviewer",
        "reviewed_at",
        "gauge_time",
        "gauge_level",
    )
    fields = readonly_fields + ("status", "review_note", "follow_up", "responsible_team", "action_note")
    ordering = ("-submitted_at",)
    @admin.display(description="Field follow-up")
    def work_status(self, obj):
        return obj.get_follow_up_display() or ("Needs assignment" if obj.status=="verified" else "—")

    def get_urls(self):
        from django.urls import path
        return [path("handover/", self.admin_site.admin_view(self.handover), name="api_handover")] + super().get_urls()

    @staticmethod
    def revision(report):
        from django.utils.crypto import salted_hmac
        return salted_hmac("handover", repr((report.pk, report.status, report.follow_up,
            report.action_updated, report.responsible_team, report.action_note))).hexdigest()

    @transaction.atomic
    def assign_from_queue(self, request):
        from django.core.exceptions import PermissionDenied
        from django.shortcuts import get_object_or_404, redirect
        from django.http import HttpResponseBadRequest
        from django.contrib import messages
        qs = self.get_queryset(request)
        report = get_object_or_404(qs, pk=request.POST.get("report"))
        if not self.has_change_permission(request, report):
            raise PermissionDenied
        team = request.POST.get("responsible_team","").strip()
        note = request.POST.get("action_note","").strip()
        if not team or not note or len(team)>100 or len(note)>500:
            return HttpResponseBadRequest("Enter a team (1–100 characters) and an action (1–500 characters).")
        if (report.status != "verified" or report.follow_up not in ("","assigned")
                or request.POST.get("revision") != self.revision(report)
                or not qs.filter(pk=report.pk,status="verified",follow_up=report.follow_up,
                    action_updated=report.action_updated).update(follow_up="assigned",
                    responsible_team=team,action_note=note,action_updated=timezone.now())):
            self.message_user(request,"Report changed. Review the latest queue before retrying.",messages.ERROR)
        else:
            self.log_change(request,report,"Updated team and next action from shift handover.")
            self.message_user(request,f"{report.place} saved for {team}.")
        return redirect("admin:api_handover")

    def handover(self, request):
        from django.core.exceptions import PermissionDenied
        from django.template.response import TemplateResponse
        from django.urls import reverse
        if not self.has_view_permission(request):
            raise PermissionDenied
        if request.method == "POST":
            return self.assign_from_queue(request)
        now = timezone.now()
        groups = {"Needs verification": [], "Needs assignment": [], "In progress": []}
        reports = self.get_queryset(request).filter(status__in=["pending","verified"]).exclude(follow_up="closed").order_by("submitted_at","pk")
        for report in reports:
            if report.status == "pending":
                group, action = "Needs verification", "Check photo, location and observation time"
            elif not report.follow_up:
                group, action = "Needs assignment", "Assign a team and record the next action"
            else:
                group, action = "In progress", report.action_note or "Confirm next action"
            minutes = max(0, int((now-report.submitted_at).total_seconds()//60))
            groups[group].append(dict(report=report, revision=self.revision(report) if report.status=="verified" and self.has_change_permission(request,report) else None, place=report.place, team=report.responsible_team or "Unassigned", action=action, review_note=report.review_note.strip() if report.status == "pending" else "",
                wait=f"{minutes//60}h {minutes%60:02d}m", url=reverse("admin:api_floodreport_change",args=[report.pk])))
        return TemplateResponse(request,"admin/handover.html",dict(self.admin_site.each_context(request),
            title="Majuli shift handover", groups=groups, checked=now, total=sum(map(len,groups.values()))))

    def get_queryset(self, request):
        return super().get_queryset(request).defer("photo")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def evidence(self, obj):
        return format_html(
            '<img alt="Report evidence" style="max-width: min(640px,75vw)" src="data:image/jpeg;base64,{}">',
            base64.b64encode(obj.photo).decode(),
        )

    @transaction.atomic
    def save_model(self, request, obj, form, change):
        if set(form.changed_data) & {"follow_up","responsible_team","action_note"}:
            obj.action_updated = timezone.now()
        if not set(form.changed_data) & {"status","review_note"}:
            super().save_model(request, obj, form, change)
            return
        obj.reviewer = request.user
        obj.reviewed_at = timezone.now()
        if obj.status == "verified":
            obj.gauge_time, obj.gauge_level = prior_stage(obj.observed_at)
        else:
            obj.gauge_time = obj.gauge_level = None
        super().save_model(request, obj, form, change)
        # Evidence review is independent of model training.


@admin.register(FieldModel)
class FieldModelAdmin(admin.ModelAdmin):
    list_display = ("state", "updated_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


from .models import ForecastSnapshot, FeedState


class MonitoringLog(admin.ModelAdmin):
    list_filter = ("source",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ForecastSnapshot)
class ForecastLog(MonitoringLog):
    list_display = ("source", "captured")
    ordering = ("-captured",)
    date_hierarchy = "captured"


@admin.register(FeedState)
class MonitorState(MonitoringLog):
    list_display = ("source", "attempted", "last_good", "next_run", "failures", "error")
