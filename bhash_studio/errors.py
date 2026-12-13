class StudioError(Exception):
    """An actionable Hindi message safe to display to the developer."""


def source_location(line, column, message):
    return f"पंक्ति {line}, स्थान {column} — {message}"


class FormatError(StudioError):
    def __init__(self, message, source, offset):
        self.line = source.count("\n", 0, offset) + 1
        self.column = offset - source.rfind("\n", 0, offset)
        super().__init__(source_location(self.line, self.column, message))
