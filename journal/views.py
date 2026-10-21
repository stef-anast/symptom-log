from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods, require_safe

from .forms import DateRangeForm, RegistrationForm, SymptomEntryForm
from .models import SymptomEntry


@never_cache
@require_safe
def home(request):
    if request.user.is_authenticated:
        return redirect("journal:entry_list")
    return render(request, "journal/home.html")


@sensitive_post_parameters("password1", "password2")
@never_cache
@require_http_methods(["GET", "POST"])
def register(request):
    if request.user.is_authenticated:
        return redirect("journal:entry_list")

    form = RegistrationForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Account created. You can now log in.")
        return redirect("journal:login")

    return render(request, "registration/register.html", {"form": form})


@login_required
@never_cache
@require_safe
def entry_list(request):
    entries = SymptomEntry.objects.filter(owner=request.user)
    filter_form = DateRangeForm(request.GET)
    filters_valid = filter_form.is_valid()
    if filters_valid:
        if start_at := filter_form.cleaned_data.get("start_at"):
            entries = entries.filter(recorded_at__gte=start_at)
        if end_before := filter_form.cleaned_data.get("end_before"):
            entries = entries.filter(recorded_at__lt=end_before)
    else:
        entries = entries.none()

    page_obj = Paginator(entries, 20).get_page(request.GET.get("page"))
    trend_limit = 100
    trend_entries = list(
        entries.only("symptom_name", "severity", "recorded_at")[:trend_limit]
    )
    trend_entries.reverse()
    return render(
        request,
        "journal/entry_list.html",
        {
            "page_obj": page_obj,
            "filter_form": filter_form,
            "filters_valid": filters_valid,
            "has_filters": bool(
                request.GET.get("start_date") or request.GET.get("end_date")
            ),
            "timezone_name": timezone.get_current_timezone_name(),
            "trend_entries": trend_entries,
            "trend_data": [
                {
                    "x": int(entry.recorded_at.timestamp() * 1000),
                    "y": entry.severity,
                    "symptom": entry.symptom_name,
                }
                for entry in trend_entries
            ],
            "trend_limit": trend_limit,
            "trend_limited": page_obj.paginator.count > trend_limit,
        },
    )


@login_required
@never_cache
@require_http_methods(["GET", "HEAD", "POST"])
def entry_create(request):
    form = SymptomEntryForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        entry = form.save(commit=False)
        entry.owner = request.user
        entry.save()
        messages.success(request, "Entry added.")
        return redirect("journal:entry_list")

    return render(
        request,
        "journal/entry_form.html",
        {"form": form, "title": "Add entry", "submit_label": "Save entry"},
    )


@login_required
@never_cache
@require_http_methods(["GET", "HEAD", "POST"])
def entry_edit(request, pk):
    entry = get_object_or_404(SymptomEntry.objects.filter(owner=request.user), pk=pk)
    form = SymptomEntryForm(
        request.POST if request.method == "POST" else None, instance=entry
    )
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Entry updated.")
        return redirect("journal:entry_list")

    return render(
        request,
        "journal/entry_form.html",
        {"form": form, "title": "Edit entry", "submit_label": "Save changes"},
    )


@login_required
@never_cache
@require_http_methods(["GET", "HEAD", "POST"])
def entry_delete(request, pk):
    entry = get_object_or_404(SymptomEntry.objects.filter(owner=request.user), pk=pk)
    if request.method == "POST":
        entry.delete()
        messages.success(request, "Entry deleted.")
        return redirect("journal:entry_list")

    return render(request, "journal/entry_confirm_delete.html", {"entry": entry})
