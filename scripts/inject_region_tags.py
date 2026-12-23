#!/usr/bin/env python3
"""
scripts/inject_region_tags.py - Injects standardized [REGION: ...] tags into index.html
to allow instant regex/grep navigation and automated indexing.
"""

import re
from pathlib import Path

TARGETS = [
    Path("/home/chris/Projects/MemoryVisualizer/index.html"),
    Path("/home/chris/Projects/MemoryVisualizer/docs/mockups/interactive-demo.html")
]

TAGS = [
    (r'(\.workspace\s*\{)', r'/* [REGION: CSS_WORKSPACE] */\n    \1'),
    (r'(\.editor-pane\s*\{)', r'/* [REGION: CSS_EDITOR] */\n    \1'),
    (r'(\.memory-column\s*\{)', r'/* [REGION: CSS_MEMORY_COLUMN] */\n    \1'),
    (r'(\.section-stack\s*\{)', r'/* [REGION: CSS_STACK] */\n    \1'),
    (r'(\.section-heap\s*\{)', r'/* [REGION: CSS_HEAP] */\n    \1'),
    (r'(\.cell-register\s*\{)', r'/* [REGION: CSS_CELL_REGISTERS] */\n    \1'),
    (r'(\.node-chunk\s*\{)', r'/* [REGION: CSS_HEAP_NODES] */\n    \1'),
    (r'(#svg-arrows\s*\{)', r'/* [REGION: CSS_SVG_ARROWS] */\n    \1'),
    (r'(footer\s*\{)', r'/* [REGION: CSS_STATUS_BAR] */\n    \1'),
    (r'(<header class="app-header">)', r'<!-- [REGION: HTML_HEADER] -->\n  \1'),
    (r'(<div class="workspace">)', r'<!-- [REGION: HTML_WORKSPACE] -->\n  \1'),
    (r'(<footer>)', r'<!-- [REGION: HTML_STATUS_BAR] -->\n  \1'),
    (r'(const CODE_LINES = \[)', r'// [REGION: JS_CODE_LINES]\n    \1'),
    (r'(const EXECUTION_STEPS = \[)', r'// [REGION: JS_EXECUTION_STEPS]\n    \1'),
    (r'(const ADDR_MAP = \{)', r'// [REGION: JS_ADDR_MAP]\n    \1'),
    (r'(function formatAddr\()', r'// [REGION: JS_FORMAT_ADDR]\n    \1'),
    (r'(function renderCode\()', r'// [REGION: JS_RENDER_CODE]\n    \1'),
    (r'(function renderStep\()', r'// [REGION: JS_RENDER_STEP]\n    \1'),
    (r'(function renderArrows\()', r'// [REGION: JS_RENDER_ARROWS]\n    \1'),
    (r'(function setupHoverInteractions\()', r'// [REGION: JS_HOVER_INTERACTIONS]\n    \1'),
    (r'(document\.getElementById\("btn-prev"\)\.addEventListener)', r'// [REGION: JS_EVENT_LISTENERS]\n    \1'),
    (r'(\s*// INICIAR\s*\n\s*const urlParams)', r'\n    // [REGION: JS_INIT]\n    // INICIAR\n    const urlParams'),
]

for target in TARGETS:
    if not target.exists():
        continue
    content = target.read_text(encoding="utf-8")
    for pattern, replacement in TAGS:
        # Check if already tagged
        tag_match = re.search(r'\[REGION:\s*([A-Z0-9_]+)\]', replacement)
        if tag_match:
            tag_name = tag_match.group(1)
            if f"[REGION: {tag_name}]" in content:
                continue
        content = re.sub(pattern, replacement, content, count=1)
    target.write_text(content, encoding="utf-8")
    print(f"[+] Region tags injected into {target}")
