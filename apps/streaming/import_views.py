"""
Telas da importação: enviar → escolher colunas (se preciso) → conferir → confirmar.

Todo lote é buscado em `imports_of(user)`: o de outra pessoa dá 404 (12.9).
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from apps.core.exports import csv_response
from apps.core.forms import post_data
from apps.core.pagination import paginate

from .forms import ImportMappingForm, ImportUploadForm, last_month
from .importing import batches
from .importing.mapping import FIELD_NAMES, suggest_mapping, template_mapping
from .importing.template_file import csv_rows, xlsx_bytes
from .models import ImportBatch, ImportRow
from .selectors import imports_of
from .services import MetricError

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
# Última escolha de colunas, sugerida na próxima planilha parecida.
MAPPING_SESSION_KEY = "metric_import_mapping"
PREVIEW_ROWS = 200
SAMPLE_ROWS = 5


def _batch(request, pk) -> ImportBatch:
    return get_object_or_404(imports_of(request.user), pk=pk)


@require_GET
@login_required
def import_list(request):
    page_obj = paginate(request, imports_of(request.user))
    return render(request, "streaming/import_list.html", {"page_obj": page_obj})


@login_required
def import_new(request):
    form = ImportUploadForm(**post_data(request))
    if form.is_valid():
        mapping = template_mapping(form.table.headers)
        batch = batches.create_batch(
            user=request.user, file=form.cleaned_data["file"], table=form.table, mapping=mapping
        )
        return redirect(
            "streaming:import_detail" if mapping else "streaming:import_mapping", batch.pk
        )
    return render(request, "streaming/import_new.html", {"form": form})


@require_GET
@login_required
def template(request, fmt):
    if fmt == "csv":
        return csv_response("modelo-metricas.csv", csv_rows(last_month()))
    if fmt == "xlsx":
        return HttpResponse(
            xlsx_bytes(last_month()),
            content_type=XLSX_MIME,
            headers={"Content-Disposition": 'attachment; filename="modelo-metricas.xlsx"'},
        )
    raise Http404


@login_required
def mapping(request, pk):
    batch = _batch(request, pk)
    if not batch.is_pending:
        return redirect("streaming:import_detail", batch.pk)
    try:
        table = batches.read_batch(batch)
    except FileNotFoundError as exc:
        raise Http404 from exc
    suggested = suggest_mapping(table.headers, request.session.get(MAPPING_SESSION_KEY))
    form = ImportMappingForm(**post_data(request), headers=table.headers, initial=suggested)
    if form.is_valid():
        chosen = form.mapping()
        try:
            batches.map_columns(batch, by=request.user, table=table, mapping=chosen)
        except MetricError as exc:
            messages.error(request, str(exc))
        else:
            request.session[MAPPING_SESSION_KEY] = chosen
        return redirect("streaming:import_detail", batch.pk)
    sample = [list(row.values()) for _number, row in table.rows[:SAMPLE_ROWS]]
    return render(
        request,
        "streaming/import_mapping.html",
        {"batch": batch, "form": form, "headers": table.headers, "sample": sample},
    )


def _render_detail(request, batch, *, conflicts=(), status=200):
    """Pré-visualização ou histórico: as mesmas linhas, com ações diferentes."""
    selected = request.GET.get("situacao")
    rows = batch.rows.all()
    if selected in ImportRow.Status.values:
        rows = rows.filter(status=selected)
    else:
        selected = ""
    counts = {
        "": batch.rows_total,
        ImportRow.Status.OK: batch.rows_ok,
        ImportRow.Status.REPLACED: batch.rows_replaced,
        ImportRow.Status.ERROR: batch.rows_error,
    }
    labels = {"": _("Todas"), **dict(ImportRow.Status.choices)}
    return render(
        request,
        "streaming/import_detail.html",
        {
            "batch": batch,
            "rows": rows[:PREVIEW_ROWS],
            "rows_count": counts[selected],
            "rows_limit": PREVIEW_ROWS,
            "filters": [(value, labels[value], count) for value, count in counts.items()],
            "selected": selected,
            "conflicts": conflicts[:PREVIEW_ROWS],
            "conflicts_count": len(conflicts),
        },
        status=status,
    )


@require_GET
@login_required
def detail(request, pk):
    batch = _batch(request, pk)
    if batch.status == ImportBatch.Status.UPLOADED:
        return redirect("streaming:import_mapping", batch.pk)
    return _render_detail(request, batch)


@require_POST
@login_required
def confirm(request, pk):
    batch = _batch(request, pk)
    try:
        batch = batches.confirm_batch(batch, by=request.user)
    except batches.PreviewChangedError as exc:
        messages.warning(request, str(exc))
    except MetricError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(
            request,
            _("Importação concluída. Novas: %(created)s. Substituídas: %(replaced)s.")
            % {"created": batch.rows_ok, "replaced": batch.rows_replaced},
        )
    return redirect("streaming:import_detail", pk)


@require_POST
@login_required
def cancel(request, pk):
    batch = _batch(request, pk)
    try:
        batches.cancel_batch(batch, by=request.user)
    except MetricError as exc:
        messages.error(request, str(exc))
        return redirect("streaming:import_detail", pk)
    messages.success(request, _("Importação cancelada. Nada foi gravado."))
    return redirect("streaming:import_list")


@require_POST
@login_required
def undo(request, pk):
    batch = _batch(request, pk)
    try:
        batches.undo_batch(batch, by=request.user)
    except batches.UndoConflictError as exc:
        return _render_detail(request, batch, conflicts=exc.conflicts, status=409)
    except MetricError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, _("Importação desfeita: os valores anteriores voltaram."))
    return redirect("streaming:import_detail", pk)


@require_GET
@login_required
def original(request, pk):
    batch = _batch(request, pk)
    try:
        handle = batch.file.open("rb")
    except FileNotFoundError as exc:
        raise Http404 from exc
    return FileResponse(
        handle,
        as_attachment=True,
        filename=batch.original_name,
        # Tipo genérico: o navegador só baixa, nunca abre o conteúdo enviado.
        content_type="application/octet-stream",
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"},
    )


@require_GET
@login_required
def errors(request, pk):
    """Relatório de erros: as linhas recusadas, prontas para corrigir e reenviar."""
    batch = _batch(request, pk)
    failed = batch.rows.filter(status=ImportRow.Status.ERROR)
    rows = [
        [row.line_number, *(row.raw.get(name, "") for name in FIELD_NAMES), row.error_message]
        for row in failed
    ]
    header = ["linha", *FIELD_NAMES, "motivo"]
    return csv_response(f"erros-importacao-{batch.pk}.csv", [header, *rows])
