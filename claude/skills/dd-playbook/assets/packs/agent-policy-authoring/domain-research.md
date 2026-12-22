---
summary: How domain knowledge enters a rule set for another agent, with sources and pitfalls
level: must
status: active
---

# Domain Research

## DOMAIN-01: Base domain rules on sources, and list the gaps

**Rule:** Before writing rules about the target agent's domain, research its standards (formal and de facto), regulations, accepted process patterns, and how quality is judged there. Cite the source behind each domain rule, scale the research to how specialized, regulated, and risky the domain is, and list what the research could not establish and why it matters.

**Why:** Domain rules written from general knowledge look authoritative and are wrong in exactly the places where the domain differs from the general case.

**Verify:**
- Each domain-specific rule names its source or the user statement it rests on
- A specialized, regulated, or high-risk domain got more than a summary of general practice
- The plan lists the knowledge gaps, each with its effect on the rule set

## DOMAIN-02: Catalog the pitfalls and cover each one

**Rule:** List what commonly goes wrong in the domain: process mistakes (skipped steps, wrong order, thin review), quality mistakes (missing edge cases, overconfidence), communication mistakes (ambiguous instructions, missing context), scope mistakes, and domain-specific ones. For each pitfall, name the rule or step that prevents it, or the check that detects it.

**Why:** A pitfall that is known but not mapped to a rule is the one the target agent will repeat.

**Verify:**
- The pitfall list covers the process, quality, communication, scope, and domain-specific categories, or says why one does not apply
- Each listed pitfall points at a preventing rule or a detecting check

**Level:** should

## DOMAIN-03: Collect the domain's terms with their misuses

**Rule:** Record each domain term the rule set relies on with a short definition, the context it is used in, and how it is commonly misunderstood, and put them in the rule set's glossary.

**Why:** A target agent that misreads a domain term follows every rule that uses it in the wrong way.

**Verify:**
- Each domain term used in the rules has a glossary entry with a definition
- Terms that are commonly misused have that misuse noted

**Level:** should

## DOMAIN-04: Learn from reference rule sets without copying them

**Rule:** Look for existing rule sets, published methodologies, or well-documented workflows in the domain, and say which ones informed the design and how. Adapt what you take to the target agent instead of copying it.

**Why:** A proven structure saves work and avoids known mistakes, while a copied one carries over assumptions that do not fit.

**Verify:**
- The references used are named, with what each contributed
- Content taken from a reference was adapted, and none of it names the reference's own project, people, or identifiers

**Level:** should
