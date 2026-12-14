---
name: dd-commit-rules
description: "Shared commit message rules and technical constraints, loaded before writing a commit message. Use when the user asks about \"commit message rules\", \"commit conventions\", or \"how to write a commit message\". Not typically invoked directly."
---

# Commit Rules

## Commit Message Rules

- Match the style from `git log -n 10 --oneline`
- Concise and descriptive
- Imperative mood, present tense
- Aim for ≤100 characters in the subject
- No commit description—summarize everything in the message
- When a commit includes changes written by someone who is not the commit's author, credit each of them with a trailer: `git commit -m "subject" --trailer "Co-authored-by: Name <email>"`, one `--trailer` per person. Copy the name and email exactly from where their authorship is recorded (their commits, trailers, or a patch's `From:` header). Never guess an email, and give bot accounts no trailer.
- Don't reference `.daily-dev/` content (filenames, requirement IDs, shell references, headings) in commit messages. `.daily-dev/` is gitignored, so these references would be opaque to anyone reading without local copies.

## Technical Constraints

- Use `git commit -m "message"` directly—do not use heredoc syntax (sandbox blocks temp file creation)
- Never bypass commit signing (`--no-gpg-sign`, `-c commit.gpgsign=false`). If signing fails, use `request_user_input` to let the user resolve it—they may need to approve a key prompt.
