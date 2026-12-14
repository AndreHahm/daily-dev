#!/usr/bin/env bash
# Daily-Dev secret scrub: PostToolUse hook for shell and MCP tools.
# Replaces known token formats, private key blocks, KEY=value lines with
# secret-looking names, and JSON fields with secret-looking names by
# [REDACTED] in the tool's output, before the agent reads it. Every string in
# the tool response is scrubbed, so it covers stdout, stderr, and MCP results.
#
# Prints nothing when the output holds no match. Fails open: without jq, or on
# input it cannot parse, it leaves the output unchanged.

set -uo pipefail

command -v jq >/dev/null 2>&1 || exit 0

jq -c '
  def redact:
    gsub("(?s)-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(-----END [A-Z ]*PRIVATE KEY-----|$)"; "[REDACTED PRIVATE KEY]")
    | gsub("sk-[A-Za-z0-9_-]{20,}"; "[REDACTED]")
    | gsub("gh[pousr]_[A-Za-z0-9]{36,}"; "[REDACTED]")
    | gsub("github_pat_[A-Za-z0-9_]{60,}"; "[REDACTED]")
    | gsub("glpat-[A-Za-z0-9_-]{20,}"; "[REDACTED]")
    | gsub("(AKIA|ASIA)[A-Z0-9]{16}"; "[REDACTED]")
    | gsub("xox[abposr]-[A-Za-z0-9-]+"; "[REDACTED]")
    | gsub("eyJ[A-Za-z0-9_-]+\\.eyJ[A-Za-z0-9_-]+(\\.[A-Za-z0-9_-]+)?"; "[REDACTED]")
    | gsub("SG\\.[A-Za-z0-9_-]{20,}\\.[A-Za-z0-9_-]{20,}"; "[REDACTED]")
    | gsub("(sk|rk)_live_[A-Za-z0-9]+"; "[REDACTED]")
    | gsub("(?m)^(?<k>[ \\t]*(export[ \\t]+)?[A-Za-z0-9_]*(SECRET|TOKEN|KEY|PASSWORD|PASSWD|CREDENTIAL)[A-Za-z0-9_]*[ \\t]*[=:][ \\t]*)\\S.*$"; "\(.k)[REDACTED]")
    | gsub("(?i)(?<k>\"[A-Za-z0-9_-]*(token|secret|password|passwd|api_?key|private_?key|credential)[A-Za-z0-9_-]*\"[ \\t]*:[ \\t]*)\"[^\"]+\""; "\(.k)\"[REDACTED]\"");
  (.tool_response // empty) as $orig
  | ($orig | walk(if type == "string" then redact else . end)) as $new
  | if $new == $orig then empty
    else {hookSpecificOutput: {hookEventName: "PostToolUse", updatedToolOutput: $new}}
    end
' 2>/dev/null || exit 0
