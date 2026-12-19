import pytest
from django import forms
from django.test import RequestFactory
from django_htmx.middleware import HtmxDetails

from apps.core.forms import BootstrapFormMixin
from apps.core.http import htmx_redirect
from apps.core.pagination import paginate
from apps.core.tests.testapp.models import Note

rf = RequestFactory()


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("page", "expected_number"),
    [("1", 1), ("3", 3), ("99", 3), ("abc", 1), ("0", 3), ("-2", 3), (None, 1)],
)
def test_paginate_handles_valid_and_invalid_pages(page, expected_number):
    Note.objects.bulk_create([Note(title=f"N{i:02}") for i in range(45)])
    request = rf.get("/", {"page": page} if page is not None else {})

    page_obj = paginate(request, Note.objects.order_by("title"))

    assert page_obj.number == expected_number
    assert page_obj.paginator.per_page == 20
    assert page_obj.paginator.num_pages == 3


@pytest.mark.django_db
def test_paginate_custom_size():
    Note.objects.bulk_create([Note(title=f"N{i}") for i in range(5)])

    page_obj = paginate(rf.get("/"), Note.objects.order_by("pk"), per_page=2)

    assert len(page_obj.object_list) == 2


def _request(htmx):
    request = rf.get("/", headers={"HX-Request": "true"} if htmx else {})
    request.htmx = HtmxDetails(request)
    return request


def test_htmx_redirect_regular_request():
    response = htmx_redirect(_request(htmx=False), "core:health")

    assert response.status_code == 302
    assert response["Location"] == "/saude/"


def test_htmx_redirect_htmx_request_uses_header():
    response = htmx_redirect(_request(htmx=True), "core:health")

    assert response.status_code == 200
    assert response["HX-Redirect"] == "/saude/"


def test_htmx_redirect_without_middleware_attribute():
    response = htmx_redirect(rf.get("/"), "/destino/")

    assert response["Location"] == "/destino/"


class SampleForm(BootstrapFormMixin, forms.Form):
    name = forms.CharField()
    notes = forms.CharField(widget=forms.Textarea, required=False)
    kind = forms.ChoiceField(choices=[("a", "A"), ("b", "B")])
    agree = forms.BooleanField(required=False)
    options = forms.MultipleChoiceField(
        choices=[("x", "X")], widget=forms.CheckboxSelectMultiple, required=False
    )
    file = forms.FileField(required=False)
    styled = forms.CharField(required=False, widget=forms.TextInput(attrs={"class": "mono"}))


def test_bootstrap_mixin_adds_widget_classes():
    form = SampleForm()

    assert form.fields["name"].widget.attrs["class"] == "form-control"
    assert form.fields["notes"].widget.attrs["class"] == "form-control"
    assert form.fields["kind"].widget.attrs["class"] == "form-select"
    assert form.fields["agree"].widget.attrs["class"] == "form-check-input"
    assert "class" not in form.fields["options"].widget.attrs
    assert form.fields["file"].widget.attrs["class"] == "form-control"
    assert form.fields["styled"].widget.attrs["class"] == "mono form-control"


def test_bootstrap_mixin_marks_invalid_fields():
    form = SampleForm(data={"name": "", "kind": "a"})

    assert not form.is_valid()
    assert "is-invalid" in form.fields["name"].widget.attrs["class"]
    assert "is-invalid" not in form.fields["kind"].widget.attrs["class"]
    # Validar de novo não duplica a classe.
    form.full_clean()
    assert form.fields["name"].widget.attrs["class"].count("is-invalid") == 1


def test_post_data_binds_only_on_post():
    from apps.core.forms import post_data

    empty_post = rf.post("/", {})
    assert post_data(empty_post)["data"] is empty_post.POST  # POST vazio também vincula
    assert "files" in post_data(empty_post)
    assert post_data(rf.get("/", {"a": "1"})) == {}
