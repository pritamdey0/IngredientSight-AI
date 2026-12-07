import re


def normalize_ingredient(name: str) -> str:
    name = name.strip()
    name = re.sub(r"^[\d.]+\s*", "", name)
    name = re.sub(r"\s+", " ", name)
    return name.strip(" ,;:-")


def normalize_ingredients(items: list[str]) -> list[str]:
    output, seen = [], set()
    for item in items:
        cleaned = normalize_ingredient(item)
        key = cleaned.casefold()
        if cleaned and key not in seen:
            output.append(cleaned)
            seen.add(key)
    return output
