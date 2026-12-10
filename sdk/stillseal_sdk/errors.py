# Copyright (c) 2026 A.Insiders Network. All rights reserved.
"""User-facing SDK errors. The archive engine keeps its own messages."""


class SdkError(ValueError):
    """A local key, path, or archive error suitable for display."""
