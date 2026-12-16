"""Every edition's migrations, in version order; ``Edition.config_version`` is the newest."""

from daily_dev.core.editions import Edition
from daily_dev.update.migrations import claude, codex
from daily_dev.update.migrations.base import Migration

BY_EDITION: dict[str, tuple[Migration, ...]] = {"claude": claude.MIGRATIONS, "codex": codex.MIGRATIONS}


def for_edition(edition: Edition) -> tuple[Migration, ...]:
    return BY_EDITION[edition.name]
