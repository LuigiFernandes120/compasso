import pytest
from django.http import HttpResponse
from django.test import RequestFactory

from apps.core import http
from apps.core.http import FileSlice, ranged_file_response
from apps.core.middleware import MULTIPART_OVERHEAD, UploadLimitMiddleware

# Fechar a resposta dispara `request_finished`, que confere as conexões com o banco.
pytestmark = pytest.mark.django_db

CONTENT = bytes(range(100))


@pytest.fixture
def path(tmp_path):
    file = tmp_path / "a.bin"
    file.write_bytes(CONTENT)
    return file


def get(path, value=None):
    headers = {"Range": value} if value else {}
    response = ranged_file_response(RequestFactory().get("/", headers=headers), path, "audio/wav")
    body = b"".join(response.streaming_content) if response.streaming else response.content
    response.close()
    return response, body


def test_full_file_without_range(path):
    response, body = get(path)

    assert (response.status_code, body) == (200, CONTENT)
    assert response["Accept-Ranges"] == "bytes"
    assert response["Content-Length"] == "100"
    assert response["Content-Type"] == "audio/wav"
    assert "Content-Range" not in response


@pytest.mark.parametrize(
    ("header", "start", "end"),
    [
        ("bytes=0-9", 0, 9),
        ("bytes=10-10", 10, 10),
        ("bytes=90-", 90, 99),
        ("bytes=0-", 0, 99),
        ("bytes=-5", 95, 99),
        ("bytes=-500", 0, 99),
        ("bytes=95-500", 95, 99),
    ],
)
def test_partial(path, header, start, end):
    response, body = get(path, header)

    assert (response.status_code, body) == (206, CONTENT[start : end + 1])
    assert response["Content-Range"] == f"bytes {start}-{end}/100"
    assert response["Content-Length"] == str(end - start + 1)


@pytest.mark.parametrize(
    "header",
    ["bytes=100-", "bytes=9-5", "bytes=-0", "bytes=-", "bytes=a-b", "bytes=5", "bytes=" + "9" * 99],
)
def test_unsatisfiable(path, header):
    response, body = get(path, header)

    assert (response.status_code, body) == (416, b"")
    assert response["Content-Range"] == "bytes */100"


@pytest.mark.parametrize("header", ["bytes=0-1,5-6", "items=0-1"])
def test_ignored_ranges_return_everything(path, header):
    response, body = get(path, header)

    assert (response.status_code, body) == (200, CONTENT)


def test_empty_file(tmp_path):
    empty = tmp_path / "vazio"
    empty.write_bytes(b"")

    assert get(empty)[1] == b"" and get(empty)[0].status_code == 200
    assert get(empty, "bytes=0-")[0].status_code == 416


def test_reads_in_blocks_and_closes(path, monkeypatch):
    monkeypatch.setattr(http, "BLOCK_SIZE", 40)
    piece = FileSlice(path, 10, 85)

    assert [len(block) for block in piece] == [40, 40, 5]
    piece.close()
    assert piece._file.closed


def test_file_is_closed_even_if_never_read(path, monkeypatch):
    pieces = []

    def spy(*args):
        pieces.append(FileSlice(*args))
        return pieces[-1]

    monkeypatch.setattr(http, "FileSlice", spy)
    ranged_file_response(RequestFactory().get("/"), path, "audio/wav").close()

    assert [piece._file.closed for piece in pieces] == [True]


class TestUploadLimitMiddleware:
    def call(self, length):
        request = RequestFactory().post("/")
        request.META["CONTENT_LENGTH"] = length
        return UploadLimitMiddleware(lambda request: HttpResponse("ok"))(request)

    def test_limit(self, settings):
        limit = settings.MAX_UPLOAD_BYTES + MULTIPART_OVERHEAD

        assert self.call(str(limit)).status_code == 200
        refused = self.call(str(limit + 1))
        assert refused.status_code == 413 and "100" in refused.text

    @pytest.mark.parametrize("length", ["", "abc"])
    def test_missing_or_invalid_header(self, length):
        assert self.call(length).status_code == 200

    def test_runs_before_csrf(self, settings):
        order = settings.MIDDLEWARE
        assert order.index("apps.core.middleware.UploadLimitMiddleware") < order.index(
            "django.middleware.csrf.CsrfViewMiddleware"
        )
