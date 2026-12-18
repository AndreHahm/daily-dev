import json

import pytest

from daily_dev.core.answers import Answers, Option, Question
from daily_dev.core.result import InputNeeded

SCOPE = Question("scope", "Where should skills load?", (Option("user", "User"), Option("repository", "Repository")))
TRUST = Question("trust", "Trust the project?", (Option("trust", "Trust"), Option("skip", "Skip")), user_only=True)
CONFLICT = Question("conflict", "A file changed.", (Option("merge", "Merge"), Option("stop", "Stop")), yes="stop")
SKILLS = Question("exclude", "Leave out?", (Option("dd-a", "a"), Option("dd-b", "b")), multiple=True)


def write(tmp_path, data):
    path = tmp_path / "answers.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_no_terminal_and_no_answer_lists_every_missing_question():
    with pytest.raises(InputNeeded) as raised:
        Answers(interactive=False).resolve([SCOPE, TRUST])
    assert [q.id for q in raised.value.questions] == ["scope", "trust"]


def test_yes_picks_the_recommended_option_but_never_a_user_only_one():
    answers = Answers(yes=True, interactive=False)
    assert answers.resolve([SCOPE, CONFLICT, SKILLS]) == {"scope": "user", "conflict": "stop", "exclude": []}
    with pytest.raises(InputNeeded) as raised:
        answers.resolve([SCOPE, TRUST])
    assert [q.id for q in raised.value.questions] == ["trust"]


def test_an_answers_file_overrides_yes(tmp_path):
    answers = Answers(write(tmp_path, {"scope": "repository", "exclude": ["dd-b"]}), yes=True, interactive=False)
    assert answers.resolve([SCOPE, SKILLS]) == {"scope": "repository", "exclude": ["dd-b"]}


def test_an_answers_file_carries_user_only_answers_only_when_confirmed(tmp_path):
    file = write(tmp_path, {"trust": "trust"})
    unconfirmed = Answers(file, interactive=False)
    with pytest.raises(InputNeeded):
        unconfirmed.resolve([TRUST])
    assert "--confirm-user-answers" in unconfirmed.warnings[0]
    assert Answers(file, confirm_user_answers=True, interactive=False).resolve([TRUST]) == {"trust": "trust"}


@pytest.mark.parametrize("bad", [{"scope": "moon"}, {"exclude": "dd-a"}, {"exclude": ["dd-z"]}])
def test_an_invalid_answer_is_an_error(tmp_path, bad):
    with pytest.raises(ValueError, match="must be"):
        Answers(write(tmp_path, bad), interactive=False).resolve([SCOPE, SKILLS])


def test_an_answers_file_must_hold_an_object(tmp_path):
    with pytest.raises(ValueError, match="JSON object"):
        Answers(write(tmp_path, ["scope"]))


def test_a_terminal_is_asked_after_every_preset_answer(tmp_path):
    asked = []

    def ask(question):
        asked.append(question.id)
        return question.options[-1].value

    answers = Answers(write(tmp_path, {"scope": "user"}), interactive=True, ask=ask)
    assert answers.resolve([SCOPE, TRUST]) == {"scope": "user", "trust": "skip"}
    assert asked == ["trust"]


def test_questions_as_json():
    data = TRUST.to_json()
    assert data["userOnly"] is True
    assert data["options"][0] == {"value": "trust", "label": "Trust", "description": "", "recommended": True}


def test_without_a_terminal_answers_never_prompt(monkeypatch):
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    assert Answers().interactive is False


UNINSTALL = Question(
    "other-scope",
    "Uninstall the other install first?",
    (Option("uninstall", "Uninstall it first"), Option("stop", "Stop")),
    user_only=True,
    yes="stop",
)


def test_a_user_only_question_with_a_safe_yes_answer_takes_it(tmp_path):
    assert Answers(yes=True, interactive=False).resolve([UNINSTALL]) == {"other-scope": "stop"}
    with pytest.raises(InputNeeded) as raised:
        Answers(write(tmp_path, {"other-scope": "uninstall"}), interactive=False).resolve([UNINSTALL])
    assert raised.value.warnings


def test_a_missing_or_broken_answers_file_is_a_usage_problem(tmp_path):
    from daily_dev.core.result import UsageProblem

    with pytest.raises(UsageProblem, match="cannot read"):
        Answers(tmp_path / "missing.json")
    (tmp_path / "broken.json").write_text("{", encoding="utf-8")
    with pytest.raises(UsageProblem, match="cannot read"):
        Answers(tmp_path / "broken.json")


def test_json_output_never_prompts(monkeypatch):
    monkeypatch.setattr("daily_dev.core.answers.has_terminal", lambda: True)
    assert Answers(json_output=True).interactive is False
    assert Answers().interactive is True


def test_a_multi_choice_question_marks_and_checks_its_yes_default(monkeypatch):
    import questionary

    from daily_dev.core.answers import prompt

    seen = {}

    class Asked:
        def __init__(self, choices):
            self.choices = choices

        def unsafe_ask(self):  # Enter: the checked choices
            return [c.value for c in self.choices if c.checked]

    def checkbox(text, choices):
        seen["checked"] = [c.value for c in choices if c.checked]
        return Asked(choices)

    monkeypatch.setattr(questionary, "checkbox", checkbox)
    recorded = Question("exclude", "Leave out?", SKILLS.options, multiple=True, yes=["dd-b"])
    assert prompt(recorded) == ["dd-b"], "Enter keeps the recorded values"
    assert seen["checked"] == ["dd-b"]
    assert [o["recommended"] for o in recorded.to_json()["options"]] == [False, True]
    assert prompt(SKILLS) == [] and seen["checked"] == [], "with no default nothing starts checked"
    assert [o["recommended"] for o in SKILLS.to_json()["options"]] == [False, False]
    assert [o["recommended"] for o in SCOPE.to_json()["options"]] == [True, False], "a single choice marks its first"
