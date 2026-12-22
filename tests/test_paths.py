import json
import random

from toolshake.paths import leaf_paths, leaves, project, prunable


def shake(value, drop, seen=None):
    drop = set(drop)
    return project(value, drop, prunable(seen or leaf_paths([value]), drop))


def test_leaf_paths(payload):
    assert leaf_paths([payload]) == [
        "/total",
        "/items/*/id",
        "/items/*/title",
        "/items/*/user/login",
        "/items/*/user/url",
        "/items/*/tags/*",
        "/items/*/tags",
    ]


def test_special_keys_do_not_collide():
    value = {"a/b": 1, "a": {"b": 2}, "*": 3, "~2": 4, "l": [5]}
    paths = leaf_paths([value])
    assert len(paths) == 5
    for path, leaf in leaves(value):
        assert leaf not in [v for _, v in leaves(shake(value, [path]))]


def test_project_drops_only_listed_leaves(payload):
    out = shake(payload, ["/items/*/user/url", "/total"])
    assert "total" not in out
    assert out["items"][0]["user"] == {"login": "ada"}


def test_empty_shell_disappears_when_all_children_are_dropped(payload):
    out = shake(payload, ["/items/*/user/url", "/items/*/user/login"])
    assert "user" not in out["items"][0]


def test_list_length_survives_when_one_item_lacks_the_kept_field():
    out = shake({"items": [{"id": 1, "x": 1}, {"x": 2}]}, ["/items/*/x"])
    assert out == {"items": [{"id": 1}, {}]}


def test_unknown_field_is_kept_even_inside_a_dropped_container(payload):
    seen = leaf_paths([payload])
    payload["items"][0]["user"]["role"] = "admin"
    out = shake(payload, ["/items/*/user/url", "/items/*/user/login"], seen)
    assert out["items"][0]["user"] == {"role": "admin"}
    assert "user" not in out["items"][1]


def test_omitted_reports_the_highest_container(payload):
    drop = {"/items/*/user/url", "/items/*/user/login", "/total"}
    omitted = set()
    project(payload, drop, prunable(leaf_paths([payload]), drop), omitted)
    assert omitted == {"/items/*/user", "/total"}


def test_input_is_not_changed(payload):
    before = json.dumps(payload)
    shake(payload, leaf_paths([payload]))
    assert json.dumps(payload) == before


def test_random_values_keep_exactly_the_undropped_leaves():
    rng = random.Random(0)

    def make(depth):
        kind = rng.random()
        if depth == 0 or kind < 0.3:
            return rng.choice([None, True, 1.5, "x", [], {}])
        if kind < 0.6:
            return [make(depth - 1) for _ in range(rng.randint(1, 3))]
        return {
            k: make(depth - 1) for k in rng.sample(["a", "b/c", "*", "~", ""], rng.randint(1, 4))
        }

    for _ in range(500):
        value = {"root": make(4)}
        paths = leaf_paths([value])
        assert shake(value, []) == value
        drop = {p for p in paths if rng.random() < 0.5}
        kept = [(p, v) for p, v in leaves(value) if p not in drop]
        # Emptied containers may appear as new empty leaves; real leaves must match.
        out = [(p, v) for p, v in leaves(shake(value, drop)) if (p, v) in kept or v not in ([], {})]
        assert [x for x in out if x[1] not in ([], {})] == [x for x in kept if x[1] not in ([], {})]
