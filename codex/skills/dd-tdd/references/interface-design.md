# Interface Design for Testability

## Deep Modules

Prefer a **deep module**: a small interface hiding a substantial implementation. Avoid **shallow modules**, whose large interface mostly passes calls through. When designing an interface, ask:

- Can it have fewer functions or methods?
- Can the parameters be simpler?
- Can more complexity move inside?

Fewer entry points mean fewer tests; simpler parameters mean simpler test setup.

## Testable Shapes

**Accept dependencies, don't create them:**

```
# Testable
function process_order(order, payment_gateway)

# Hard to test
function process_order(order):
    gateway = ConcretePaymentGateway()
```

**Return results instead of mutating state:**

```
# Testable
function calculate_discount(cart) -> Discount

# Hard to test
function apply_discount(cart):
    cart.total = cart.total - discount
```
