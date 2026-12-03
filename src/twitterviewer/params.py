"""Allowed values of the request parameters."""

from typing import Literal

Scope = Literal["thread", "post", "conversation"]
"""Post links only: the author's thread (default), the linked post, or thread plus replies."""

Stats = Literal["all", "root", "off"]
"""Engagement numbers in rendered documents: all posts (default), the first post, or none."""

TextFormat = Literal["markdown", "obsidian", "text"]
JsonFormat = Literal["json", "markdown", "obsidian", "text"]
Paper = Literal["a4", "letter"]
