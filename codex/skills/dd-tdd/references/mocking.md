# When to Mock

Substitute only at **system boundaries**:

- External services and remote APIs
- Time and randomness
- Databases and the file system, when a real test instance is impractical. Look for one first: the project's existing test services (a compose file, a container setup, a local service the test command already starts), then a disposable instance of the same product, such as a container or an embedded engine. Until a setup the project does not have yet is approved, a substitute may stand in.

Use the real thing for:

- The project's own modules and classes
- Internal collaborators
- Anything the project controls

## Designing Boundaries for Substitution

**Pass dependencies in** rather than constructing them inside, so a test can hand in a substitute. See "Accept dependencies, don't create them" in [interface-design.md](interface-design.md#testable-shapes) for the shape.

**Prefer one function per external operation** over a single generic request function:

```
# GOOD: each operation can be substituted with one fixed response
api.get_user(id)
api.list_orders(user_id)
api.create_order(data)

# BAD: the fake must branch on the request to decide what to return
api.request(path, options)
```

With per-operation functions, each fake returns one shape, test setup has no conditionals, and each test shows which operations it touches.
