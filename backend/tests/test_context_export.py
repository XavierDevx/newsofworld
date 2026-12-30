"""Export of context dossiers to the static JSON the site reads."""

import json
from pathlib import Path
from typing import Any

import pytest

from now.context_export import export, main

ROOT = Path(__file__).parents[2]
DOSSIERS = ROOT / "context" / "dossiers"
Data = dict[str, Any]


def dossier(dossier_id: str = "los-bronces-2026", *, reviewed: bool = False, **extra: Any) -> Data:
    data: Data = json.loads((DOSSIERS / "los-bronces-2026.json").read_text(encoding="utf-8"))
    data["id"] = dossier_id
    if reviewed:
        for item in data["evidence"]:
            item["checked"] = "reviewed"
        data["licence"] = "CC BY-SA 4.0"
    return data | extra


def concept(name: str = "copper") -> Data:
    text = {"en": name, "es": name}
    return {"id": "Q753", "name": text, "why": text, "evidence": ["E1"]}


def src_with(tmp_path: Path, *dossiers: Data) -> Path:
    src = tmp_path / "src"
    src.mkdir(exist_ok=True)
    for old in src.glob("*.json"):
        old.unlink()
    for data in dossiers:
        (src / f"{data['id']}.json").write_text(json.dumps(data), encoding="utf-8")
    return src


def read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def files(folder: Path) -> list[str]:
    return sorted(p.name for p in folder.iterdir())


def test_unreviewed_dossiers_are_not_exported(tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert export(src_with(tmp_path, dossier()), out) == []
    assert read(out / "index.json") == []
    assert files(out) == ["index.json"]


def test_drafts_flag_exports_them_marked(tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert export(src_with(tmp_path, dossier()), out, drafts=True) == ["los-bronces-2026"]
    data = read(out / "los-bronces-2026.json")
    assert data["draft"] is True
    assert "rejected" not in data
    rejected = {r["event"] for r in dossier()["rejected"]}
    assert rejected and rejected.isdisjoint(e["id"] for e in data["events"])
    used = {
        i
        for part in ("events", "relations", "positions")
        for x in data[part]
        for i in x["evidence"]
    }
    assert {e["id"] for e in data["evidence"]} == used
    assert read(out / "index.json")[0].keys() == {"id", "title", "as_of", "draft"}
    assert read(out / "index.json")[0]["draft"] is True


def test_a_reviewed_dossier_is_published_and_not_a_draft(tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert export(src_with(tmp_path, dossier(reviewed=True)), out) == ["los-bronces-2026"]
    assert read(out / "los-bronces-2026.json")["draft"] is False


def test_index_is_newest_first(tmp_path: Path) -> None:
    out = tmp_path / "out"
    src = src_with(tmp_path, dossier("a-old"), dossier("b-new", as_of="2026-12-29"))
    export(src, out, drafts=True)
    assert [d["id"] for d in read(out / "index.json")] == ["b-new", "a-old"]


def test_shared_concept_links_both_dossiers(tmp_path: Path) -> None:
    out = tmp_path / "out"
    src = src_with(
        tmp_path, dossier("one", concepts=[concept()]), dossier("two", concepts=[concept()])
    )
    export(src, out, drafts=True)
    for here, there in (("one", "two"), ("two", "one")):
        also = read(out / f"{here}.json")["concepts"][0]["also_in"]
        assert [d["id"] for d in also] == [there]


def test_an_unpublished_dossier_is_not_linked(tmp_path: Path) -> None:
    out = tmp_path / "out"
    src = src_with(
        tmp_path,
        dossier("one", reviewed=True, concepts=[concept()]),
        dossier("two", concepts=[concept()]),
    )
    export(src, out)
    assert read(out / "one.json")["concepts"][0]["also_in"] == []


def test_one_concept_id_with_two_names_fails(tmp_path: Path) -> None:
    src = src_with(
        tmp_path, dossier("one", concepts=[concept()]), dossier("two", concepts=[concept("iron")])
    )
    with pytest.raises(ValueError, match="one.*two"):
        export(src, tmp_path / "out", drafts=True)


def test_a_withdrawn_dossier_is_removed(tmp_path: Path) -> None:
    out = tmp_path / "out"
    export(src_with(tmp_path, dossier(reviewed=True)), out)
    export(src_with(tmp_path), out)
    assert files(out) == ["index.json"]


def test_a_folder_that_is_not_an_export_is_left_alone(tmp_path: Path) -> None:
    out = tmp_path / "out"
    out.mkdir()
    (out / "package.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="not an export"):
        export(src_with(tmp_path), out)
    assert files(out) == ["package.json"]


@pytest.mark.parametrize("bad_id", ["index", "Los Bronces", "../x"])
def test_an_id_that_cannot_be_a_file_name_is_refused(tmp_path: Path, bad_id: str) -> None:
    src = src_with(tmp_path)
    (src / "a.json").write_text(json.dumps(dossier(bad_id)), encoding="utf-8")
    with pytest.raises(ValueError, match="id"):
        export(src, tmp_path / "out", drafts=True)


def test_an_invalid_dossier_exports_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out"
    src = src_with(tmp_path, dossier(reviewed=True), dossier("broken", now=[]))
    assert main([str(src), str(out)]) == 2
    assert "broken" in capsys.readouterr().err
    assert not out.exists()


def test_a_missing_source_folder_is_an_error(tmp_path: Path) -> None:
    # a mistyped path must not read as "everything was withdrawn"
    assert main([str(tmp_path / "nope"), str(tmp_path / "out")]) == 2


def test_committed_export_matches_the_dossiers(tmp_path: Path) -> None:
    out = tmp_path / "out"
    export(DOSSIERS, out)
    committed = ROOT / "frontend" / "public" / "context"
    assert files(committed) == files(out)
    for name in files(out):
        assert read(committed / name) == read(out / name), name


def test_reviewed_links_without_a_licence_are_not_published(tmp_path: Path) -> None:
    out = tmp_path / "out"
    data = dossier(reviewed=True)
    del data["licence"]
    assert export(src_with(tmp_path, data), out) == []
