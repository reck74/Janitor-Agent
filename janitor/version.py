"""Fork-only helper that converts a PEP 440 version to Janitor's display form.

Janitor declares its version once, in ``pyproject.toml``, as
``<hermes>+janitor.N`` (PEP 440-valid); upstream keeps the ``0.0.0``
placeholder there and derives its own from git tags, so
``hermes_cli.version_info`` reports the declared version for a Janitor
checkout (touchpoint ``version``). The banner, CLI ``--version``, and git tag
use a hyphen instead because humans read ``1.0.4-janitor.1`` more naturally
than ``1.0.4+janitor.1``.

This module is the only place that performs the character conversion. It
takes the raw string as input (rather than importing the canonical value)
so a test can call it deterministically without depending on import order.
"""
from __future__ import annotations


def display_version(raw: str) -> str:
    """Return the version suitable for end-user display.

    Conversion rule: the FIRST ``+`` in the version string is replaced
    with ``-``. Pre-release segments that legitimately use ``+`` in some
    PEP 440 contexts are not affected because Janitor versions never
    carry a pre-release segment.
    """
    return raw.replace("+", "-", 1)
