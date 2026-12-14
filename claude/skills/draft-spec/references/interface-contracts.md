# Interface Contracts

Read this when the spec defines or changes an interface that people or other programs use directly: a command-line tool, an HTTP or RPC API, a library's public API, a file or message format, or configuration keys. Write the contract as a `### Interface Contract` subsection of `## Design`, covering the parts below that apply.

## Syntax and Options

The exact invocation shape (command, endpoint, function signature, or file layout), every option or field with its type, default, and whether it is required. Name conflicting or mutually exclusive options explicitly.

## Examples

At least one realistic input with its exact output for the main success path, and one for the most likely failure. Exact examples catch ambiguity that prose hides.

```
Input:  <invocation, request, or call>
Output: <exact human-readable output, response, or return value>
```

## Machine-Readable Output

When the interface has a machine-readable mode (JSON, structured logs, an API response body), state:

- The schema: field names, types, and which fields are always present.
- Stability: which fields other programs may rely on, and how the format is versioned.
- Separation from presentation: no colors, progress bars, or prose mixed into the machine-readable stream.

## Errors and Exit Semantics

Every failure the interface can report: its identifier (exit code, status code, or error type), its name, its meaning, and what the caller should do. When the project already has an error namespace, reuse its codes instead of inventing new ones. Say which failures leave state unchanged and which can leave partial changes behind.

## Compatibility With Current Behavior

When the spec changes an existing interface, list current behavior next to the new behavior, and mark each difference as compatible or breaking. A breaking change needs a requirement that justifies it.
