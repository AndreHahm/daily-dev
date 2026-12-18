"""Questions and where their answers come from: an answers file, ``--yes``, or a prompt in a terminal."""

import json
import re
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from daily_dev.core.result import InputNeeded, UsageProblem

Answer = str | list[str]


@dataclass(frozen=True)
class Option:
    value: str
    label: str
    description: str = ""


@dataclass(frozen=True)
class Question:
    """A question with its options, the recommended one first, or a text question with a ``pattern``.

    A user-only question never takes ``--yes``, and an answers file may answer it only with
    ``--confirm-user-answers``. ``yes`` overrides the answer ``--yes`` gives (for example, Stop). A text
    question takes ``--yes`` only when it has a ``default``.
    """

    id: str
    text: str
    options: tuple[Option, ...]
    user_only: bool = False
    multiple: bool = False
    yes: Answer | None = None
    pattern: str | None = None
    default: str | None = None

    @property
    def recommended(self) -> Answer | None:
        if self.yes is not None:
            return self.yes
        if self.pattern is not None:
            return self.default
        return [] if self.multiple else self.options[0].value

    def check(self, value: Any) -> Answer:
        if self.pattern is not None:
            if not isinstance(value, str) or not re.fullmatch(self.pattern, value):
                msg = f"the answer to {self.id} must match {self.pattern}"
                raise UsageProblem(msg)
            return value
        allowed = {option.value for option in self.options}
        if self.multiple:
            if not isinstance(value, list) or not all(isinstance(v, str) and v in allowed for v in value):
                msg = f"the answer to {self.id} must be a list of {sorted(allowed)}"
                raise UsageProblem(msg)
            return list(value)
        if not isinstance(value, str) or value not in allowed:
            msg = f"the answer to {self.id} must be one of {sorted(allowed)}"
            raise UsageProblem(msg)
        return value

    def _marked(self, index: int, option: Option) -> bool:
        """Whether ``option`` is recommended: for a multi-choice question, one of the values ``--yes`` gives."""
        if self.multiple:
            chosen = self.recommended
            return isinstance(chosen, list) and option.value in chosen
        return index == 0

    def to_json(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "text": self.text,
            "options": [
                {"value": o.value, "label": o.label, "description": o.description, "recommended": self._marked(i, o)}
                for i, o in enumerate(self.options)
            ],
            "multiple": self.multiple,
            "userOnly": self.user_only,
            **({"pattern": self.pattern, "default": self.default} if self.pattern is not None else {}),
        }


def has_terminal() -> bool:
    """questionary returns ``[]`` for piped input and raises on ``/dev/null``, so prompt only in a terminal."""
    return sys.stdin.isatty() and sys.stdout.isatty()


def prompt(question: Question) -> Answer:
    import questionary

    if question.pattern is not None:
        pattern = question.pattern
        answer: Any = questionary.text(
            question.text,
            default=question.default or "",
            validate=lambda text: bool(re.fullmatch(pattern, text)) or f"must match {pattern}",
        ).unsafe_ask()
    elif question.multiple:
        # Checked as --yes would answer, so Enter keeps the default (for a reconfigure, the recorded values).
        chosen = question.recommended if isinstance(question.recommended, list) else []
        choices = [
            questionary.Choice(o.label, value=o.value, description=o.description or None, checked=o.value in chosen)
            for o in question.options
        ]
        answer = questionary.checkbox(question.text, choices=choices).unsafe_ask()
    else:
        choices = [
            questionary.Choice(o.label, value=o.value, description=o.description or None) for o in question.options
        ]
        answer = questionary.select(question.text, choices=choices, default=choices[0]).unsafe_ask()
    return question.check(answer)


class Answers:
    """Answers for one run: the answers file first, then ``--yes``, then a prompt in a terminal."""

    def __init__(
        self,
        file: Path | None = None,
        *,
        yes: bool = False,
        confirm_user_answers: bool = False,
        json_output: bool = False,
        interactive: bool | None = None,
        ask: Callable[[Question], Answer] = prompt,
    ) -> None:
        self.given: dict[str, Any] = {}
        if file is not None:
            try:
                data = json.loads(file.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as error:
                msg = f"cannot read the answers file {file}: {error}"
                raise UsageProblem(msg) from error
            if not isinstance(data, dict):
                msg = f"{file} must hold a JSON object of question id to answer"
                raise UsageProblem(msg)
            self.given = data
        self.yes = yes
        self.confirm_user_answers = confirm_user_answers
        # Under --json, stdout carries the envelope, so a prompt there would corrupt it.
        self.interactive = (has_terminal() and not json_output) if interactive is None else interactive
        self.ask_one = ask
        self.warnings: list[str] = []

    def _preset(self, question: Question) -> Answer | None:
        if question.id in self.given:
            if question.user_only and not self.confirm_user_answers:
                self.warnings.append(
                    f"{question.id} is a question only the user may answer; "
                    "the answers file carries it only with --confirm-user-answers"
                )
            else:
                return question.check(self.given[question.id])
        if self.yes:
            if not question.user_only:
                return question.recommended  # None for a text question without a default
            # Only a safe answer such as Stop is declared as a user-only question's --yes answer.
            if question.yes is not None:
                return question.yes
        return None

    def resolve_all(
        self, build: Callable[[dict[str, Answer]], Sequence[Question]], known: dict[str, Answer] | None = None
    ) -> dict[str, Answer]:
        """Answer the questions ``build`` returns for the answers so far, until it returns no new one.

        ``build`` asks a follow-up question only once the answer it depends on is known, so the missing questions
        raised in InputNeeded are every question that can be asked with the answers given. ``known`` holds
        answers an earlier run of the same operation already took.
        """
        answers: dict[str, Answer] = dict(known or {})
        missing: dict[str, Question] = {}
        while new := [q for q in build(answers) if q.id not in answers and q.id not in missing]:
            for question in new:
                value = self._preset(question)
                if value is None and self.interactive:
                    value = self.ask_one(question)
                if value is None:
                    missing[question.id] = question
                else:
                    answers[question.id] = value
        if missing:
            raise InputNeeded(list(missing.values()), self.warnings, answered=answers)
        return answers

    def resolve(self, questions: Sequence[Question]) -> dict[str, Answer]:
        """Answer every question before the command writes anything; raise InputNeeded for the rest."""
        answers: dict[str, Answer] = {}
        missing: list[Question] = []
        for question in questions:
            value = self._preset(question)
            if value is None:
                missing.append(question)
            else:
                answers[question.id] = value
        if missing and not self.interactive:
            raise InputNeeded(missing, self.warnings)
        for question in missing:
            answers[question.id] = self.ask_one(question)
        return answers
