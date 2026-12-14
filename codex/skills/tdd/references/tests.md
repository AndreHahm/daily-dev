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
