import re


def generate_edge_name(name: str) -> str:
    # Convert camelCase to snake_case (e.g., "filedWith" → "filed_with")
    name = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name)
    return name.lower().replace(" ", "_").replace("'", "")
