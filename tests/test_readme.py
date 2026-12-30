# Author: Victor Ibhafidon
# Date: 2026-12-30
# Purpose: Documentation drift checks, required sections must stay present.
# Connections: Reads README.md, fails CI if a needed section goes missing.

from pathlib import Path

README = (Path(__file__).resolve().parent.parent / "README.md").read_text()


def test_honest_limitations_section_present():
    assert "## Honest limitations" in README


def test_system_design_diagrams_present():
    assert "## System design" in README
    assert "High-Level Design" in README
    assert "Low-Level Design" in README
    assert README.count("```mermaid") >= 2


def test_no_em_dashes():
    assert "\u2014" not in README


def test_author_and_licence_present():
    assert "Victor Ibhafidon" in README
    assert "MIT" in README
