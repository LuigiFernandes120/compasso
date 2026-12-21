import copy

import pytest

from apps.compositions import diff


def section(text="", kind="verse", label=""):
    return {"kind": kind, "label": label, "text": text}


def kinds(before, after):
    return [row[0] for row in diff.diff_lines(before, after)]


@pytest.fixture
def snapshot():
    return {
        "metadata": {
            "title": "Maré",
            "status": "draft",
            "key": "",
            "bpm": 90,
            "language": "pt-BR",
            "explicit": False,
            "isrc": "",
            "current_stage": "",
            "notes": "",
            "references": "",
            "genre": 1,
            "composed_on": "2026-01-31",
            "tags": ["calma", "mar"],
            "artist_profile_ids": [7],
        },
        "credits": [{"participant_id": 3, "role": "composer"}],
        "sections": [section("a")],
        "attachments": [
            {"attachment_id": 5, "title": "Guia", "category": "demo", "version_number": 1}
        ],
        "labels": {
            "genre": "MPB",
            "artists": {"7": "Lia"},
            "participants": {"3": "Rui"},
        },
    }


class TestLines:
    def test_equal(self):
        assert kinds("a\nb", "a\nb") == ["equal", "equal"]

    def test_added(self):
        assert diff.diff_lines("a\nc", "a\nb\nc")[1] == ("added", "", "b")

    def test_removed(self):
        assert diff.diff_lines("a\nb\nc", "a\nc")[1] == ("removed", "b", "")

    def test_changed_line_marks_only_the_changed_words(self):
        [(kind, left, right)] = diff.diff_lines("o mar azul", "o mar verde")

        assert kind == "changed"
        assert left == 'o mar <del class="cp-diff-word">azul</del>'
        assert right == 'o mar <ins class="cp-diff-word">verde</ins>'

    def test_uneven_block_pairs_the_first_lines(self):
        assert kinds("um", "dois\ntres") == ["changed", "added"]
        assert kinds("um\ndois", "tres") == ["changed", "removed"]

    def test_empty_text(self):
        assert diff.diff_lines("", "") == []
        assert diff.render_text_diff("", "") == ""
        assert kinds("", "a") == ["added"]
        assert kinds("a", "") == ["removed"]

    @pytest.mark.parametrize(
        ("before", "after"),
        [
            ("<script>x</script>", "<script>x</script>"),
            ("<script>x</script>", "<script>y</script>"),
            ("", "<script>x</script>"),
            ("<script>x</script>", ""),
        ],
    )
    def test_html_is_escaped(self, before, after):
        html = diff.render_text_diff(before, after)

        assert "<script" not in html and "script" in html
        assert "&lt;" in html


class TestSections:
    def test_same_sections(self):
        [result] = diff.section_diffs([section("a")], [section("a")])

        assert (result.status, result.moved, result.old_heading) == ("equal", None, "")

    def test_swapped_sections_are_moved(self):
        verse, chorus = section("a b c"), section("x y z", "chorus")
        results = diff.section_diffs([verse, chorus], [chorus, verse])

        assert [r.status for r in results] == ["equal", "equal"]
        assert [r.moved for r in results if r.moved] in ([(2, 1)], [(1, 2)])

    def test_only_the_section_that_changed_order_is_moved(self):
        a, b, c = section("a"), section("b", "chorus"), section("c", "bridge")

        results = diff.section_diffs([a, b, c], [c, a, b])

        assert [r.moved for r in results] == [(3, 1), None, None]

    def test_inserting_a_section_moves_nothing(self):
        a, b = section("a"), section("b", "chorus")

        results = diff.section_diffs([a, b], [section("i", "intro"), a, b])

        assert [r.status for r in results] == ["added", "equal", "equal"]
        assert not any(r.moved for r in results)

    def test_moved_and_edited(self):
        before = [section("a b c d"), section("x", "chorus"), section("y", "bridge")]
        after = [before[1], before[2], section("a b c e")]

        result = diff.section_diffs(before, after)[2]

        assert (result.status, result.moved) == ("changed", (1, 3))

    def test_removed_section_stays_next_to_its_neighbour(self):
        a, b, c = section("a"), section("b", "chorus"), section("c", "bridge")

        results = diff.section_diffs([a, b, c], [a, c])

        assert [r.status for r in results] == ["equal", "removed", "equal"]

    def test_removed_first_section_comes_first(self):
        a, b = section("a"), section("b", "chorus")

        assert [r.status for r in diff.section_diffs([a, b], [b])] == ["removed", "equal"]

    def test_same_kind_pairs_with_most_similar_text(self):
        before = [section("um dois tres"), section("sol mar areia")]
        after = [section("sol mar vento"), section("um dois quatro")]

        results = diff.section_diffs(before, after)

        assert [r.status for r in results] == ["changed", "changed"]
        assert "areia" in results[0].html and "tres" in results[1].html

    def test_changed_kind_is_shown_as_rename(self):
        [result] = diff.section_diffs([section("a b c")], [section("a b c", "chorus")])

        assert (result.status, result.old_heading) == ("changed", "Verso")
        assert result.heading == "Refrão"

    def test_empty_lyrics(self):
        assert diff.section_diffs([], []) == []
        assert [r.status for r in diff.section_diffs([section()], [])] == ["removed"]


class TestSnapshotChanges:
    def test_only_changed_fields(self, snapshot):
        after = copy.deepcopy(snapshot)
        after["metadata"].update(bpm=120, explicit=True)

        rows = [
            (str(row["label"]), row["before"], row["after"])
            for row in diff.metadata_changes(snapshot, after)
        ]

        assert rows == [("BPM", "90", "120"), ("Letra explícita", "Não", "Sim")]

    def test_display_values(self, snapshot):
        values = {str(row["label"]): row["value"] for row in diff.metadata_rows(snapshot)}

        assert values["Gênero"] == "MPB"
        assert values["Tags"] == "calma, mar"
        assert values["Artistas"] == "Lia"
        assert values["Data de criação"] == "31/01/2026"
        assert values["Tom"] == diff.EMPTY

    def test_unknown_choice_is_shown_as_saved(self, snapshot):
        snapshot["metadata"]["status"] = "extinto"

        assert diff.display_value(snapshot, "status") == "extinto"

    def test_attachments_and_credits(self, snapshot):
        after = copy.deepcopy(snapshot)
        after["attachments"][0]["version_number"] = 2
        after["attachments"].append(
            {"attachment_id": 9, "title": "Capa", "category": "cover", "version_number": 1}
        )
        after["credits"] = [{"participant_id": 3, "role": "lyricist"}]

        files = diff.attachment_changes(snapshot, after)
        people = diff.credit_changes(snapshot, after)

        assert [item["title"] for item in files["added"]] == ["Capa"]
        assert [(item["before"], item["after"]) for item in files["changed"]] == [(1, 2)]
        assert diff.attachment_changes(after, snapshot)["removed"][0]["title"] == "Capa"
        assert len(people["added"]) == len(people["removed"]) == 1

    def test_summary(self, snapshot):
        after = copy.deepcopy(snapshot)
        after["metadata"]["bpm"] = 100
        after["sections"], after["credits"], after["attachments"] = [], [], []

        assert diff.changed_parts(snapshot, after) == ["BPM", "letra", "créditos", "arquivos"]
        assert diff.changed_parts(snapshot, snapshot) == []
