# Good and Bad Tests

A good test exercises real code paths through the public interface and describes *what* the system does, not *how*. It reads like a specification and survives internal refactors.

## Good: Observable Behavior

```
test "checkout confirms an order for a valid cart":
    cart = new_cart()
    cart.add(item)
    result = checkout(cart, payment_method)
    assert result.status == "confirmed"
```

Characteristics:

- Exercises behavior a user of the interface cares about
- Uses the public interface only
- Name states the capability, not the mechanism
- One logical assertion

## Bad: Implementation Details

```
test "checkout calls the payment processor":
    processor = spy(internal_payment_processor)
    checkout(cart, payment_method)
    assert processor.charge was called with cart.total
```

This breaks when the internals are reorganized even though checkout still works.

Red flags:

- Substituting collaborators the project owns
- Testing private functions
- Asserting on call counts or call order
- Name describes HOW, not WHAT
- Fails after a refactor that did not change behavior

## Bad: Verifying Around the Interface

```
# BAD: reaches past the interface into storage
test "create_user writes a row":
    create_user(name="Alice")
    row = storage.raw_query("users where name = Alice")
    assert row exists

# GOOD: verifies through the interface
test "a created user can be retrieved":
    user = create_user(name="Alice")
    assert get_user(user.id).name == "Alice"
```

## Bad: Tests That Cannot Fail

A test proves nothing when it would pass with the behavior broken:

- Its expected value is computed by the code under test, so it compares the code with itself. Write the expected value out, or derive it independently.
- A mock or fixture supplies the very result the test asserts, so the code under test never produces it.
- It checks that text or a call is present instead of the behavior that results. For text an agent follows as instructions, such as a prompt or skill, the red-green check is a model run on the old and the new text; when that run cannot happen, report the change as unverified rather than calling a presence check a test.

When a behavior rests on several guards, remove each guard alone, confirm the test fails, and restore it. A guard whose removal leaves the test green is either untested or not needed. A red result produced by editing code or a fixture counts only after a diff against the untouched tree shows the edit is present.

## Bad: A Shallow Test Where No Seam Reaches the Bug

When no reachable seam can exercise the bug as it actually triggered, because it needs a chain of callers or a state the seams cannot set up, do not write a shallow test at a seam that can be reached: it gives false confidence. Record the missing seam as a finding and carry it into the report.
