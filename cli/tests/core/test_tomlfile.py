import tomlkit

from daily_dev.core import tomlfile

CONFIG = """# Codex settings
model = "gpt"  # the model

[features]
plan_tool = true

[mcp_servers.a]
command = "a"
# about b

[mcp_servers.b]
command = "b"
args = ["x"]
# about the projects

[projects."/home/u/Repos/b.c"]
trust_level = "trusted"
"""


def parse(text=CONFIG):
    return tomlkit.parse(text)


def test_an_unchanged_document_round_trips_byte_for_byte(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(CONFIG, encoding="utf-8")
    assert tomlfile.dumps(tomlfile.load(path)) == CONFIG
    assert tomlfile.dumps(tomlfile.load(tmp_path / "missing.toml")) == ""


def test_set_key_creates_tables_one_level_at_a_time():
    doc = parse()
    assert tomlfile.set_key(doc, ["agents", "max_threads"], 6)
    assert not tomlfile.set_key(doc, ["agents", "max_threads"], 6)
    assert tomlfile.set_key(doc, ["features", "plan_tool"], False)
    assert tomlfile.plain(doc)["agents"] == {"max_threads": 6}
    assert "[agents]\nmax_threads = 6" in tomlfile.dumps(doc)
    assert '"agents.max_threads"' not in tomlfile.dumps(doc)


def test_get():
    doc = parse()
    assert tomlfile.get(doc, ["mcp_servers", "b", "args"]) == ["x"]
    assert tomlfile.get(doc, ["mcp_servers", "missing", "x"]) is None
    assert tomlfile.get(doc, ["model", "x"]) is None


def test_adding_a_table_keeps_the_next_headers_comment_in_front_of_it():
    doc = parse()
    assert tomlfile.set_table(doc, ["mcp_servers"], "my.server", {"url": "https://example.invalid"})
    out = tomlfile.dumps(doc)
    assert '[mcp_servers."my.server"]\nurl = "https://example.invalid"\n# about the projects\n\n[projects.' in out
    assert 'args = ["x"]\n\n[mcp_servers."my.server"]' in out
    tomlkit.parse(out)


def test_adding_a_table_before_another_header_leaves_a_blank_line():
    doc = parse('[mcp_servers.a]\ncommand = "a"\n\n[projects."/p"]\ntrust_level = "trusted"\n')
    tomlfile.set_table(doc, ["mcp_servers"], "b", {"command": "b"})
    assert 'command = "b"\n\n[projects."/p"]' in tomlfile.dumps(doc)


def test_adding_a_table_at_the_end_adds_no_blank_line():
    doc = parse()
    tomlfile.set_table(doc, ["projects"], "/home/u/other", {"trust_level": "trusted"})
    assert tomlfile.dumps(doc).endswith('[projects."/home/u/other"]\ntrust_level = "trusted"\n')


def test_adding_to_an_empty_document_writes_no_empty_parent_header():
    doc = tomlkit.document()
    tomlfile.set_table(doc, ["mcp_servers"], "x", {"url": "u"})
    assert tomlfile.dumps(doc) == '[mcp_servers.x]\nurl = "u"\n'


def test_replacing_a_table_keeps_its_trailing_comment():
    doc = parse()
    assert tomlfile.set_table(doc, ["mcp_servers"], "a", {"command": "a2"})
    assert not tomlfile.set_table(doc, ["mcp_servers"], "a", {"command": "a2"})
    assert '[mcp_servers.a]\ncommand = "a2"\n# about b\n' in tomlfile.dumps(doc)


def test_removing_the_first_table_keeps_the_comment_of_the_next():
    doc = parse()
    assert tomlfile.remove_table(doc, ["mcp_servers"], "a")
    out = tomlfile.dumps(doc)
    assert "[mcp_servers.a]" not in out
    assert "# about b\n\n[mcp_servers.b]" in out
    tomlkit.parse(out)


def test_removing_a_later_table_moves_its_comment_to_the_table_before():
    doc = parse()
    assert tomlfile.remove_table(doc, ["mcp_servers"], "b")
    out = tomlfile.dumps(doc)
    assert '[mcp_servers.a]\ncommand = "a"\n# about the projects\n\n[projects.' in out
    assert "# about b" not in out


def test_removing_the_last_table_removes_the_empty_parent():
    doc = parse()
    assert tomlfile.remove_table(doc, ["projects"], "/home/u/Repos/b.c")
    assert "projects" not in tomlfile.plain(doc)
    assert not tomlfile.remove_table(doc, ["projects"], "/home/u/Repos/b.c")
    assert not tomlfile.remove_table(doc, ["nothing"], "x")


def test_out_of_order_tables_are_edited_in_place():
    doc = parse(
        '[mcp_servers.a]\ncommand = "a"\n\n[projects."/p"]\ntrust_level = "t"\n\n[mcp_servers.b]\ncommand = "b"\n'
    )
    assert tomlfile.remove_table(doc, ["mcp_servers"], "b")
    tomlfile.set_table(doc, ["mcp_servers"], "c", {"command": "c"})
    plain = tomlfile.plain(tomlkit.parse(tomlfile.dumps(doc)))
    assert plain["mcp_servers"] == {"a": {"command": "a"}, "c": {"command": "c"}}
    assert plain["projects"] == {"/p": {"trust_level": "t"}}


def test_dotted_key_files_take_a_new_table():
    doc = parse('mcp_servers.a.command = "x"\n')
    tomlfile.set_table(doc, ["mcp_servers"], "b", {"command": "y"})
    assert tomlfile.plain(tomlkit.parse(tomlfile.dumps(doc)))["mcp_servers"] == {
        "a": {"command": "x"},
        "b": {"command": "y"},
    }


def test_removing_an_out_of_order_table_hands_its_comment_to_the_next_header_in_the_file():
    doc = parse(
        '[mcp_servers.a]\ncommand = "a"\n# about p\n\n[projects."/p"]\ntrust_level = "t"\n\n[mcp_servers.b]\ncommand = "b"\n'
    )
    tomlfile.remove_table(doc, ["mcp_servers"], "a")
    assert '# about p\n\n[projects."/p"]' in tomlfile.dumps(doc)


def test_removing_a_table_keeps_its_sub_tables_trailing_comment():
    doc = parse(
        'model = "x"\n\n[mcp_servers.a]\ncommand = "a"\n\n[mcp_servers.a.env]\nK = "v"\n# keep me\n\n'
        '[projects."/p"]\ntrust_level = "t"\n'
    )
    tomlfile.remove_table(doc, ["mcp_servers"], "a")
    out = tomlfile.dumps(doc)
    assert "# keep me\n\n[projects." in out
    assert "mcp_servers" not in out


def test_set_key_keeps_the_next_headers_comment_after_the_new_key():
    doc = parse("[features]\nx = 1\n# about agents\n\n[agents]\nmax_threads = 6\n")
    tomlfile.set_key(doc, ["features", "y"], True)
    assert tomlfile.dumps(doc) == "[features]\nx = 1\ny = true\n# about agents\n\n[agents]\nmax_threads = 6\n"


def test_set_key_tells_a_boolean_from_an_integer():
    doc = parse("[features]\nx = 1\n")
    assert tomlfile.set_key(doc, ["features", "x"], True)
    assert tomlfile.plain(doc)["features"]["x"] is True


def test_remove_key_keeps_a_table_that_holds_a_comment():
    doc = tomlkit.parse("[features]\n# my note\nx = true\n\n[agents]\nmax_threads = 16\n")
    assert tomlfile.remove_key(doc, ["features", "x"]) and tomlfile.remove_key(doc, ["agents", "max_threads"])
    assert tomlkit.dumps(doc).strip() == "[features]\n# my note"
    assert not tomlfile.remove_key(doc, ["features", "missing"])
