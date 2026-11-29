import os
from pathlib import Path
from tree_sitter_languages import get_parser

IGNORED_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".next", "dist", ".pytest_cache"}
EXT_TO_LANG = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "tsx",
}
SYMBOL_NODE_TYPES = {
    "function_definition",
    "class_definition",
    "function_declaration",
    "class_declaration",
    "method_definition",
}


def get_repo_tree(repo_dir: str, max_depth: int = 4) -> str:
    root = Path(repo_dir).resolve()
    lines: list[str] = []

    for current, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in IGNORED_DIRS)
        rel = Path(current).relative_to(root)
        depth = 0 if rel == Path(".") else len(rel.parts)
        if depth > max_depth:
            dirs[:] = []
            continue

        indent = "  " * depth
        if rel != Path("."):
            lines.append(f"{indent}{rel.name}/")
            indent = "  " * (depth + 1)

        for fname in sorted(files):
            lines.append(f"{indent}{fname}")

    return "\n".join(lines)


def _extract_symbol_name(node, source_bytes: bytes) -> str | None:
    name_node = node.child_by_field_name("name")
    if name_node is not None:
        return source_bytes[name_node.start_byte:name_node.end_byte].decode("utf-8", errors="replace")
    return None


def find_symbol(repo_dir: str, symbol_name: str) -> list[dict]:
    root = Path(repo_dir).resolve()
    matches: list[dict] = []
    parsers: dict[str, object] = {}

    for current, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in IGNORED_DIRS)
        for fname in sorted(files):
            ext = Path(fname).suffix.lower()
            lang = EXT_TO_LANG.get(ext)
            if not lang:
                continue

            if lang not in parsers:
                parsers[lang] = get_parser(lang)
            parser = parsers[lang]

            file_path = Path(current) / fname
            try:
                source_bytes = file_path.read_bytes()
            except OSError:
                continue

            tree = parser.parse(source_bytes)
            stack = [tree.root_node]
            while stack:
                node = stack.pop()
                if node.type in SYMBOL_NODE_TYPES:
                    name = _extract_symbol_name(node, source_bytes)
                    if name == symbol_name:
                        matches.append(
                            {
                                "file": file_path.relative_to(root).as_posix(),
                                "kind": node.type,
                                "start_line": node.start_point[0] + 1,
                                "end_line": node.end_point[0] + 1,
                            }
                        )
                stack.extend(reversed(node.children))

    return matches


def read_file_lines(
    repo_dir: str,
    rel_path: str,
    start_line: int = 1,
    end_line: int | None = None,
) -> str:
    root = Path(repo_dir).resolve()
    target = (root / rel_path).resolve()
    if root not in target.parents and target != root:
        raise ValueError("Path escapes repository root")
    if not target.is_file():
        raise FileNotFoundError(f"File not found: {rel_path}")

    all_lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
    start_idx = max(1, start_line) - 1
    end_idx = len(all_lines) if end_line is None else min(len(all_lines), end_line)

    numbered = [
        f"{idx}: {line}"
        for idx, line in enumerate(all_lines[start_idx:end_idx], start=start_idx + 1)
    ]
    return "\n".join(numbered)
