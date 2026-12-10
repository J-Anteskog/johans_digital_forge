# custom_admin/views.py - Komplett version med alla views
import csv

from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse_lazy
from django.utils.decorators import method_decorator
from django.views.generic import ListView, CreateView, UpdateView, DeleteView, TemplateView, DetailView
from django.utils.safestring import mark_safe
from django.views.decorators.csrf import ensure_csrf_cookie
from django.http import JsonResponse, HttpResponse
from django.utils.dateparse import parse_datetime
from django.utils import timezone
from django.contrib import messages
import json

from service.models import Service
from portfolio.models import Project
from brief.models import ProjectBrief
from analysis.models import SiteAnalysis
from analysis.tasks import start_analysis
from smedjan.models import ToolCard, BuildLogEntry
from .models import CalendarEvent


# ---------------------------
# 📊 DASHBOARD
# ---------------------------
@login_required
def dashboard(request):
    services_count = Service.objects.count()
    projects_count = Project.objects.count()
    active_services = Service.objects.filter(is_active=True).count()
    briefs_count = ProjectBrief.objects.count()
    recent_briefs = ProjectBrief.objects.order_by('-created_at')[:8]
    analyses_count = SiteAnalysis.objects.count()
    recent_analyses = SiteAnalysis.objects.order_by('-created_at')[:8]
    
    return render(request, "custom_admin/dashboard.html", {
        "services_count": services_count,
        "projects_count": projects_count,
        "active_services": active_services,
        "briefs_count": briefs_count,
        "recent_briefs": recent_briefs,
        "analyses_count": analyses_count,
        "recent_analyses": recent_analyses,
    })


# ---------------------------
# ⚙️ FÖRBÄTTRAD SERVICE ADMIN
# ---------------------------
@method_decorator(login_required, name="dispatch")
class ServiceListView(ListView):
    model = Service
    template_name = "custom_admin/service_list.html"
    context_object_name = "services"
    paginate_by = 20
    
    def get_queryset(self):
        return Service.objects.all().order_by('order', '-id')
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        
        # Lägg till statistik
        context['total_services'] = Service.objects.count()
        context['active_services'] = Service.objects.filter(is_active=True).count()
        context['inactive_services'] = Service.objects.filter(is_active=False).count()
        
        return context


@method_decorator(login_required, name="dispatch")
class ServiceCreateView(CreateView):
    model = Service
    fields = [
        "title_sv", "title_en",
        "description_sv", "description_en",
        "extra_info_sv", "extra_info_en",
        "price", "icon", "is_active", "order"
    ]
    template_name = "custom_admin/service_form.html"
    success_url = reverse_lazy("admin_services")
    
    def form_valid(self, form):
        messages.success(self.request, f'Tjänst "{form.cleaned_data["title_sv"]}" skapades.')
        return super().form_valid(form)


@method_decorator(login_required, name="dispatch")
class ServiceUpdateView(UpdateView):
    model = Service
    fields = [
        "title_sv", "title_en",
        "description_sv", "description_en",
        "extra_info_sv", "extra_info_en",
        "price", "icon", "is_active", "order"
    ]
    template_name = "custom_admin/service_form.html"
    success_url = reverse_lazy("admin_services")
    
    def form_valid(self, form):
        messages.success(self.request, f'Tjänst "{form.cleaned_data["title_sv"]}" uppdaterades.')
        return super().form_valid(form)


@method_decorator(login_required, name="dispatch")
class ServiceDeleteView(DeleteView):
    model = Service
    template_name = "custom_admin/service_confirm_delete.html"
    success_url = reverse_lazy("admin_services")
    
    def delete(self, request, *args, **kwargs):
        obj = self.get_object()
        messages.success(request, f'Tjänst "{obj.title_sv}" raderades.')
        return super().delete(request, *args, **kwargs)


# Lägg till bulk actions view
@login_required
def bulk_service_actions(request):
    """Hantera bulk-actions på tjänster"""
    if request.method == 'POST':
        action = request.POST.get('action')
        service_ids = request.POST.getlist('service_ids')
        
        if not service_ids:
            messages.error(request, 'Inga tjänster valda.')
            return redirect('admin_services')
        
        services = Service.objects.filter(id__in=service_ids)
        
        if action == 'activate':
            services.update(is_active=True)
            messages.success(request, f'{len(service_ids)} tjänster aktiverade.')
        elif action == 'deactivate':
            services.update(is_active=False)
            messages.success(request, f'{len(service_ids)} tjänster inaktiverade.')
        elif action == 'delete':
            count = services.count()
            services.delete()
            messages.success(request, f'{count} tjänster raderade.')
    
    return redirect('admin_services')


# AJAX för att uppdatera order
@login_required
def update_service_order(request):
    """AJAX för att uppdatera ordning på tjänster"""
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            service_orders = data.get('orders', [])
            
            for item in service_orders:
                Service.objects.filter(id=item['id']).update(order=item['order'])
            
            return JsonResponse({'status': 'success'})
        except Exception as e:
            return JsonResponse({'status': 'error', 'message': str(e)})
    
    return JsonResponse({'status': 'error', 'message': 'Invalid request'})


# ---------------------------
# 💼 PROJEKT ADMIN
# ---------------------------
@method_decorator(login_required, name="dispatch")
class ProjectListView(ListView):
    model = Project
    template_name = "custom_admin/project_list.html"
    context_object_name = "projects"
    ordering = ['order', '-id']


@method_decorator(login_required, name="dispatch")
class ProjectCreateView(CreateView):
    model = Project
    template_name = "custom_admin/project_form.html"
    fields = [
        "title_sv", "title_en",
        "description_sv", "description_en",
        "technologies", "github_url", "live_url",
        "image", "is_active", "is_featured", "order"
    ]
    success_url = reverse_lazy("admin_projects")


@method_decorator(login_required, name="dispatch")
class ProjectUpdateView(UpdateView):
    model = Project
    template_name = "custom_admin/project_form.html"
    fields = [
        "title_sv", "title_en",
        "description_sv", "description_en",
        "technologies", "github_url", "live_url",
        "image", "is_active", "is_featured", "order"
    ]
    success_url = reverse_lazy("admin_projects")


@method_decorator(login_required, name="dispatch")
class ProjectDeleteView(DeleteView):
    model = Project
    template_name = "custom_admin/project_confirm_delete.html"
    success_url = reverse_lazy("admin_projects")


# ---------------------------
# 🔨 SMEDJAN ADMIN — verktygskort
# ---------------------------
@method_decorator(login_required, name="dispatch")
class ToolCardListView(ListView):
    model = ToolCard
    template_name = "custom_admin/toolcard_list.html"
    context_object_name = "tools"
    ordering = ['order', 'id']


@method_decorator(login_required, name="dispatch")
class ToolCardCreateView(CreateView):
    model = ToolCard
    template_name = "custom_admin/toolcard_form.html"
    fields = [
        "title_sv", "title_en",
        "description_sv", "description_en",
        "icon", "image", "status", "progress_percent",
        "features_sv", "features_en",
        "link_url", "is_active", "order",
    ]
    success_url = reverse_lazy("admin_toolcards")


@method_decorator(login_required, name="dispatch")
class ToolCardUpdateView(UpdateView):
    model = ToolCard
    template_name = "custom_admin/toolcard_form.html"
    fields = [
        "title_sv", "title_en",
        "description_sv", "description_en",
        "icon", "image", "status", "progress_percent",
        "features_sv", "features_en",
        "link_url", "is_active", "order",
    ]
    success_url = reverse_lazy("admin_toolcards")


@method_decorator(login_required, name="dispatch")
class ToolCardDeleteView(DeleteView):
    model = ToolCard
    template_name = "custom_admin/toolcard_confirm_delete.html"
    success_url = reverse_lazy("admin_toolcards")


# ---------------------------
# 🔨 SMEDJAN ADMIN — byggloggen
# ---------------------------
@method_decorator(login_required, name="dispatch")
class BuildLogListView(ListView):
    model = BuildLogEntry
    template_name = "custom_admin/buildlog_list.html"
    context_object_name = "entries"
    ordering = ['-date', '-id']


@method_decorator(login_required, name="dispatch")
class BuildLogCreateView(CreateView):
    model = BuildLogEntry
    template_name = "custom_admin/buildlog_form.html"
    fields = ["date", "title_sv", "title_en", "description_sv", "description_en", "is_active", "order"]
    success_url = reverse_lazy("admin_buildlog")


@method_decorator(login_required, name="dispatch")
class BuildLogUpdateView(UpdateView):
    model = BuildLogEntry
    template_name = "custom_admin/buildlog_form.html"
    fields = ["date", "title_sv", "title_en", "description_sv", "description_en", "is_active", "order"]
    success_url = reverse_lazy("admin_buildlog")


@method_decorator(login_required, name="dispatch")
class BuildLogDeleteView(DeleteView):
    model = BuildLogEntry
    template_name = "custom_admin/buildlog_confirm_delete.html"
    success_url = reverse_lazy("admin_buildlog")


# ---------------------------
# 🧾 OFFERTBRIEF ADMIN
# ---------------------------
@method_decorator(login_required, name="dispatch")
class BriefListView(ListView):
    model = ProjectBrief
    template_name = "custom_admin/brief_list.html"
    context_object_name = "briefs"
    paginate_by = 25
    ordering = ["-created_at"]


@method_decorator(login_required, name="dispatch")
class BriefDetailView(DetailView):
    model = ProjectBrief
    template_name = "custom_admin/brief_detail.html"
    context_object_name = "brief"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['now'] = timezone.now()
        return context


# ---------------------------
# 📅 UPPFÖLJNING BRIEF
# ---------------------------
@login_required
def brief_set_followup(request, pk):
    brief = get_object_or_404(ProjectBrief, pk=pk)
    if request.method == 'POST':
        followup_at = request.POST.get('followup_at', '').strip()
        followup_note = request.POST.get('followup_note', '').strip()
        from django.utils.dateparse import parse_datetime
        brief.followup_at = parse_datetime(followup_at) if followup_at else None
        brief.followup_note = followup_note
        brief.save(update_fields=['followup_at', 'followup_note'])
        messages.success(request, 'Uppföljning sparad.')
    return redirect('admin_brief_detail', pk=pk)


# ---------------------------
# 🔎 ANALYSRAPPORTER ADMIN
# ---------------------------
@method_decorator(login_required, name="dispatch")
class AnalysisListView(ListView):
    model = SiteAnalysis
    template_name = "custom_admin/analysis_list.html"
    context_object_name = "analyses"
    paginate_by = 25
    ordering = ["-created_at"]


@method_decorator(login_required, name="dispatch")
class AnalysisDetailView(DetailView):
    model = SiteAnalysis
    template_name = "custom_admin/analysis_detail.html"
    context_object_name = "analysis"


# ---------------------------
# 🔁 OMANALYSERA
# ---------------------------
@login_required
def reanalyze(request, pk):
    original = get_object_or_404(SiteAnalysis, pk=pk)
    new_obj = SiteAnalysis.objects.create(
        url=original.url,
        language=original.language,
    )
    start_analysis(str(new_obj.id))
    messages.success(request, f'Ny analys startad för {original.url}')
    return redirect('admin_analysis_detail', pk=new_obj.pk)


# ---------------------------
# 📧 LEADS (E-POST OPT-IN)
# ---------------------------
@login_required
def analysis_leads(request):
    qs = SiteAnalysis.objects.filter(email_submitted=True).order_by('-created_at')

    total     = qs.count()
    consent   = qs.filter(marketing_consent=True).count()
    followup  = qs.filter(followup_sent=True).count()
    shown     = SiteAnalysis.objects.filter(email_form_shown=True).count()
    conversion = round(total / shown * 100, 1) if shown else 0

    from datetime import timedelta
    now = timezone.now()
    leads = list(qs)
    for lead in leads:
        if lead.followup_sent:
            lead.followup_status = 'sent'
        elif not lead.marketing_consent:
            lead.followup_status = 'no_consent'
        elif lead.completed_at:
            delta = (lead.completed_at + timedelta(days=3)) - now
            days = delta.days
            lead.followup_days = max(days, 0)
            lead.followup_status = 'today' if days <= 0 else 'pending'
        else:
            lead.followup_status = 'no_consent'

    if request.GET.get('export') == 'csv':
        response = HttpResponse(content_type='text/csv; charset=utf-8-sig')
        response['Content-Disposition'] = (
            f'attachment; filename="leads-{timezone.now().strftime("%Y%m%d")}.csv"'
        )
        writer = csv.writer(response)
        writer.writerow([
            'E-post', 'Telefon', 'URL', 'Domän', 'Betyg', 'Score',
            'Marknadssamtycke', 'Uppföljning skickad', 'Datum',
        ])
        for obj in qs:
            writer.writerow([
                obj.email, obj.phone or '', obj.url, obj.domain, obj.grade,
                obj.score_overall or '',
                'Ja' if obj.marketing_consent else 'Nej',
                'Ja' if obj.followup_sent else 'Nej',
                obj.created_at.strftime('%Y-%m-%d %H:%M') if obj.created_at else '',
            ])
        return response

    return render(request, 'custom_admin/analysis_leads.html', {
        'leads': leads,
        'total': total,
        'consent': consent,
        'followup': followup,
        'shown': shown,
        'conversion': conversion,
    })


# ---------------------------
# 🗓️ KALENDER (ADMIN HUB)
# ---------------------------
@method_decorator([login_required, ensure_csrf_cookie], name="dispatch")
class AdminCalendarView(TemplateView):
    template_name = "custom_admin/calendar.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        events = CalendarEvent.objects.filter(created_by=self.request.user)

        context["events_json"] = mark_safe(json.dumps([
            {
                "id": e.id,
                "title": e.title,
                "start": e.start.isoformat(),
                "end": e.end.isoformat() if e.end else e.start.isoformat(),
                "description": e.description or ""
            } for e in events
        ]))
        return context


# ---------------------------
# 🔗 API för FullCalendar
# ---------------------------
@login_required
def calendar_events_api(request):
    """AJAX-API för att skapa, uppdatera och ta bort kalenderhändelser."""
    try:
        # 📦 GET → Hämta alla händelser
        if request.method == "GET":
            events = CalendarEvent.objects.filter(created_by=request.user)
            data = [{
                "id": e.id,
                "title": e.title,
                "start": e.start.isoformat(),
                "end": e.end.isoformat() if e.end else e.start.isoformat(),
                "description": e.description,
            } for e in events]
            return JsonResponse(data, safe=False)

        # 🔨 Läs och kontrollera inkommande data
        if not request.body:
            return JsonResponse({"error": "Tom request body"}, status=400)

        body = json.loads(request.body.decode("utf-8"))

        # 🟢 POST → Skapa ny händelse
        if request.method == "POST":
            title = body.get("title")
            start = parse_datetime(body.get("start"))
            end = parse_datetime(body.get("end")) if body.get("end") else start
            desc = body.get("description", "")
            if not title or not start:
                return JsonResponse({"error": "Titel och start krävs"}, status=400)

            event = CalendarEvent.objects.create(
                title=title, start=start, end=end, description=desc, created_by=request.user
            )
            return JsonResponse({"id": event.id, "status": "created"}, status=201)

        # ✏️ PUT → Uppdatera händelse
        elif request.method == "PUT":
            event = CalendarEvent.objects.get(id=body["id"], created_by=request.user)
            event.title = body.get("title", event.title)
            event.description = body.get("description", event.description)
            event.start = parse_datetime(body.get("start")) or event.start
            event.end = parse_datetime(body.get("end")) or event.end
            event.save()
            return JsonResponse({"status": "updated"})

        # 🗑️ DELETE → Ta bort händelse
        elif request.method == "DELETE":
            CalendarEvent.objects.filter(id=body.get("id"), created_by=request.user).delete()
            return JsonResponse({"status": "deleted"})

        return JsonResponse({"error": "Ogiltig metod"}, status=405)

    except Exception as e:
        print("⚠️ FEL I calendar_events_api:", e)
        return JsonResponse({"error": str(e)}, status=500)