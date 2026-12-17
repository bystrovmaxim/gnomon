"""Schema naming shared by the server and the installer."""


def schema_name_of(name: str, version: str) -> str:
    """The schema of a version: the plugin's name and its numbers, ``notes_1_2_0``."""
    return f"{name}_{version.replace('.', '_')}"
