"""The shared result envelope every specialist returns, so one specialist's output can feed another's input.
Required top-level keys: sources (list of 'file#row' style refs), confidence (0..1), needs_human (bool).
An error result is also valid: it must set needs_human true and confidence 0."""

def validate(result, name="result"):
    problems = []
    if not isinstance(result, dict): return [f"{name}: not an object"]
    if not isinstance(result.get("needs_human"), bool): problems.append(f"{name}: needs_human must be a bool")
    c = result.get("confidence")
    if not isinstance(c, (int, float)) or not 0 <= c <= 1: problems.append(f"{name}: confidence must be 0..1")
    if "error" in result:
        if result.get("needs_human") is not True: problems.append(f"{name}: an error must hand off to a human")
    elif not isinstance(result.get("sources"), list) or not result["sources"]:
        problems.append(f"{name}: sources must be a non-empty list")
    return problems
