from django.core.paginator import Paginator
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone

from accounts.decorators import staff_required

from .models import Category
from .reports import event_sales, totals, write_csv


def _report_filters(request):
    scope = request.GET.get("scope", "")
    if scope not in ("upcoming", "past"):
        scope = ""
    return request.GET.get("category", "").strip(), request.GET.get("q", "").strip(), scope


@staff_required
def sales_report(request):
    category, q, scope = _report_filters(request)
    rows = list(event_sales(category, q, scope))
    page_obj = Paginator(rows, 20).get_page(request.GET.get("page"))

    params = request.GET.copy()
    params.pop("page", None)

    return render(request, "events/admin_report.html", {
        "page_obj": page_obj,
        "totals": totals(rows),
        "categories": Category.objects.all(),
        "category": category,
        "q": q,
        "scope": scope,
        "querystring": params.urlencode(),
    })


@staff_required
def sales_report_csv(request):
    rows = event_sales(*_report_filters(request))
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    filename = f"laporan-penjualan-{timezone.localdate().isoformat()}.csv"
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    write_csv(response, rows)
    return response