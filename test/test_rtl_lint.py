"""Source checks for RTL patterns that simulators accept but synthesis gets wrong."""
import re
from pathlib import Path

RTL_DIR = Path(__file__).resolve().parent.parent / "rtl"
RTL_SUFFIXES = {".sv", ".v", ".vh", ".svh"}

COMMENT = re.compile(r"//.*?$|/\*.*?\*/", re.DOTALL | re.MULTILINE)
DECLARATION = re.compile(r"\b(?:localparam|parameter)\b[^;]*?;", re.DOTALL)
WILDCARD_LITERAL = re.compile(r"'[sS]?[bBoOhH]\s*[0-9a-fA-F_]*[?xXzZ][0-9a-fA-F_?xXzZ]*")


def rtl_files():
    return sorted(p for p in RTL_DIR.rglob("*") if p.suffix in RTL_SUFFIXES)


def wildcard_parameters(text):
    """Returns the parameter declarations whose value has a ?, x or z digit."""
    code = COMMENT.sub("", text)
    return [d.group(0).strip() for d in DECLARATION.finditer(code) if WILDCARD_LITERAL.search(d.group(0))]


def test_finds_wildcard_parameters():
    assert wildcard_parameters("localparam OP = 8'b001???01;") == ["localparam OP = 8'b001???01;"]
    assert wildcard_parameters("parameter [3:0] P = 4'hz;") == ["parameter [3:0] P = 4'hz;"]
    assert wildcard_parameters("localparam A = 8'h12, B = 8'b1x00_0000;") != []


def test_ignores_plain_parameters_and_comments():
    assert wildcard_parameters("localparam OP = 8'b00100001;") == []
    assert wildcard_parameters("// localparam OP = 8'b001???01;") == []
    assert wildcard_parameters("localparam WIDTH = 8; always @* casez (a) 8'b1???????: b = 1; endcase") == []


def test_rtl_has_no_wildcard_parameters():
    """Yosys loses the wildcards of a named constant used in a casez list, so the hardware
    decodes differently from simulation. Write such patterns as literals or macros."""
    found = {str(p.relative_to(RTL_DIR)): wildcard_parameters(p.read_text()) for p in rtl_files()}
    found = {path: decls for path, decls in found.items() if decls}
    assert not found, found
