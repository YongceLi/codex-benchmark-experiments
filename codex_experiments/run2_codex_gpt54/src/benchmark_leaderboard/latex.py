from __future__ import annotations

import re
from pathlib import Path

from .arxiv import collapse_whitespace, normalize_text
from .models import ParsedRow, ParsedTable, SourceBundle

TABLE_BLOCK_RE = re.compile(r"\\begin\{table\*?\}.*?\\end\{table\*?\}", re.S)
TABULAR_RE = re.compile(
    r"\\begin\{(tabular\*?|tabularx|longtable|tblr)\}(?:\[[^\]]*\])?(?:\{[^{}]*\}){1,2}(.*?)\\end\{\1\}",
    re.S,
)
RULE_RE = re.compile(r"\\(?:toprule|midrule|bottomrule|hline|cline|cmidrule|hdashline)\b(?:\([^)]*\))?(?:\{[^{}]*\})*")
NON_RESULT_HINTS = (
    "distribution",
    "statistic",
    "statistics",
    "basic stats",
    "count",
    "ontology",
    "annotation",
    "example",
    "avg sessions",
    "avg turns",
    "dataset stats",
    "reliability",
    "ablation",
    "upper bound",
)


def expand_inputs(text: str, source_file: str, files: dict[str, str], depth: int = 0) -> str:
    if depth >= 5:
        return text
    source_dir = Path(source_file).parent

    def replace(match: re.Match[str]) -> str:
        target = match.group(2).strip()
        candidates = [target]
        if not Path(target).suffix:
            candidates.append(f"{target}.tex")
        for candidate in candidates:
            resolved = _resolve_file(source_dir, candidate, files)
            if resolved is not None:
                return expand_inputs(resolved[1], resolved[0], files, depth + 1)
        return ""

    return re.sub(r"\\(input|include)\{([^{}]+)\}", replace, text)


def strip_comments(text: str) -> str:
    cleaned_lines: list[str] = []
    for line in text.splitlines():
        output: list[str] = []
        escaped = False
        for char in line:
            if char == "%" and not escaped:
                break
            output.append(char)
            escaped = char == "\\" and not escaped
            if char != "\\":
                escaped = False
        cleaned_lines.append("".join(output))
    return "\n".join(cleaned_lines)


def _resolve_file(source_dir: Path, target: str, files: dict[str, str]) -> tuple[str, str] | None:
    normalized = (source_dir / target).as_posix()
    if normalized in files:
        return normalized, files[normalized]
    if target in files:
        return target, files[target]
    for name, content in files.items():
        if name.endswith(target):
            return name, content
    return None


def apply_macros(text: str, macros: dict[str, str], passes: int = 3) -> str:
    rendered = text
    for _ in range(passes):
        previous = rendered
        for name, value in macros.items():
            rendered = re.sub(
                rf"\\{re.escape(name)}(?![A-Za-z])",
                lambda _: value,
                rendered,
            )
        if rendered == previous:
            break
    return rendered


def clean_latex(text: str) -> str:
    cleaned = text
    cleaned = re.sub(r"(?<!\\)%.*", "", cleaned)
    cleaned = cleaned.replace("\\%", "%").replace("\\_", "_").replace("\\&", "&")
    cleaned = cleaned.replace("~", " ").replace("$", "")
    cleaned = re.sub(r"\\(textbf|textit|texttt|textsc|underline|emph|mathrm|mathbf|mathit)\{([^{}]*)\}", r"\2", cleaned)
    cleaned = re.sub(r"\\(multirow|makecell|shortstack)\{[^{}]*\}\{[^{}]*\}\{([^{}]*)\}", r"\2", cleaned)
    cleaned = re.sub(r"\\multicolumn\{[^{}]*\}\{[^{}]*\}\{([^{}]*)\}", r"\1", cleaned)
    cleaned = re.sub(r"\\rotatebox(?:\[[^\]]*\])?\{[^{}]*\}\{([^{}]*)\}", r"\1", cleaned)
    cleaned = re.sub(r"\\cellcolor\{[^{}]*\}", "", cleaned)
    cleaned = re.sub(r"\\(?:toprule|midrule|bottomrule|hline|cline|cmidrule|hdashline)\b(?:\([^)]*\))?(?:\{[^{}]*\})*", " ", cleaned)
    cleaned = re.sub(r"\\(?:label|caption)\{([^{}]*)\}", r"\1", cleaned)
    cleaned = re.sub(r"\\[A-Za-z@]+(?:\[[^\]]*\])?", " ", cleaned)
    cleaned = cleaned.replace("{", " ").replace("}", " ")
    return collapse_whitespace(cleaned)


def detect_variant(text: str, benchmark_name: str) -> str:
    lowered = text.lower()
    benchmark_norm = benchmark_name.lower()
    if re.search(rf"{re.escape(benchmark_norm)}(?:\s|_|-)*(?:s|small)\b", lowered):
        return f"{benchmark_name}-S"
    if re.search(rf"{re.escape(benchmark_norm)}(?:\s|_|-)*(?:m|multi)\b", lowered):
        return f"{benchmark_name}-M"
    if re.search(rf"{re.escape(benchmark_norm)}.*textsubscript.*s", lowered):
        return f"{benchmark_name}-S"
    if re.search(rf"{re.escape(benchmark_norm)}.*textsubscript.*m", lowered):
        return f"{benchmark_name}-M"
    return benchmark_name


def extract_tables(bundle: SourceBundle, benchmark_name: str) -> list[ParsedTable]:
    benchmark_norm = normalize_text(benchmark_name)
    tables: list[ParsedTable] = []
    for source_file, raw_text in bundle.files.items():
        if not source_file.endswith(".tex"):
            continue
        expanded = strip_comments(apply_macros(expand_inputs(raw_text, source_file, bundle.files), bundle.macros))
        for block in TABLE_BLOCK_RE.findall(expanded):
            if benchmark_norm not in normalize_text(block):
                continue
            caption = _extract_caption(block)
            if _is_non_result_table(caption or block):
                continue
            label = _extract_label(block)
            parsed_rows, column_contexts = _parse_table_rows(block)
            if not parsed_rows:
                continue
            tables.append(
                ParsedTable(
                    source_file=source_file,
                    caption=caption,
                    label=label,
                    variant=detect_variant(block, benchmark_name),
                    raw_block=collapse_whitespace(clean_latex(block))[:5000],
                    column_contexts=column_contexts,
                    rows=parsed_rows,
                )
            )
    return tables


def _is_non_result_table(text: str) -> bool:
    normalized = normalize_text(text)
    return any(hint in normalized for hint in NON_RESULT_HINTS)


def _extract_caption(block: str) -> str:
    match = re.search(r"\\caption\{(.*?)\}", block, re.S)
    return clean_latex(match.group(1)) if match else ""


def _extract_label(block: str) -> str | None:
    match = re.search(r"\\label\{([^{}]+)\}", block)
    return match.group(1) if match else None


def _parse_table_rows(block: str) -> tuple[list[ParsedRow], list[str]]:
    tabular_match = TABULAR_RE.search(block)
    if not tabular_match:
        return [], []
    body = tabular_match.group(2)
    raw_rows = re.split(r"\\\\(?:\[[^\]]*\])?", body)
    parsed_rows: list[ParsedRow] = []
    header_rows: list[list[str]] = []
    seen_data = False
    for raw_row in raw_rows:
        stripped = raw_row.strip()
        if not stripped:
            continue
        had_rule = bool(RULE_RE.search(stripped))
        stripped = RULE_RE.sub(" ", stripped).strip()
        if not stripped:
            if header_rows and not seen_data and had_rule:
                seen_data = True
            parsed_rows.append(ParsedRow(raw="", cells=[], rule=True))
            continue
        cells = _split_and_expand_cells(stripped)
        cleaned_cells = [clean_latex(cell) for cell in cells]
        row = ParsedRow(raw=stripped, cells=cleaned_cells, rule=False)
        if not seen_data:
            header_rows.append(cleaned_cells)
            if had_rule:
                seen_data = True
        if seen_data and had_rule:
            parsed_rows.append(ParsedRow(raw="", cells=[], rule=True))
        parsed_rows.append(row)
    parsed_rows = _fill_down(parsed_rows)
    column_contexts = _build_column_contexts(header_rows)
    return parsed_rows, column_contexts


def _split_and_expand_cells(raw_row: str) -> list[str]:
    parts = re.split(r"(?<!\\)&", raw_row)
    expanded: list[str] = []
    for part in parts:
        match = re.match(r"\s*\\multicolumn\{(\d+)\}\{[^{}]*\}\{(.*)\}\s*$", part, re.S)
        if match:
            span = int(match.group(1))
            expanded.extend([match.group(2)] * span)
            continue
        match = re.match(r"\s*\\multirow\{[^{}]*\}\{[^{}]*\}\{(.*)\}\s*$", part, re.S)
        expanded.append(match.group(1) if match else part)
    return expanded


def _is_data_row(cells: list[str]) -> bool:
    numeric_cells = sum(1 for cell in cells if extract_first_number(cell) is not None)
    text_cells = sum(1 for cell in cells if re.search(r"[A-Za-z]", cell))
    return numeric_cells > 0 and text_cells > 0


def _fill_down(rows: list[ParsedRow]) -> list[ParsedRow]:
    max_columns = max((len(row.cells) for row in rows), default=0)
    previous: list[str] = [""] * max_columns
    for row in rows:
        padded = row.cells + [""] * (max_columns - len(row.cells))
        if not row.rule:
            for idx, cell in enumerate(padded):
                if not cell and previous[idx] and not re.search(r"\d", previous[idx]):
                    padded[idx] = previous[idx]
                elif cell:
                    previous[idx] = cell
        row.cells = padded
    return rows


def _build_column_contexts(header_rows: list[list[str]]) -> list[str]:
    width = max((len(row) for row in header_rows), default=0)
    contexts: list[str] = []
    for column in range(width):
        pieces: list[str] = []
        for row in header_rows:
            if column >= len(row):
                continue
            value = row[column]
            if value and value not in pieces:
                pieces.append(value)
        contexts.append(" | ".join(pieces))
    return contexts


def extract_first_number(value: str) -> float | None:
    match = re.search(r"[-+]?\d+(?:,\d{3})*(?:\.\d+)?", value)
    if not match:
        return None
    return float(match.group(0).replace(",", ""))
