import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from report_compare import compare_field


@pytest.mark.parametrize("operator", ["<", ">", "≤", "≥", "<=", ">=", "＜", "＞"])
def test_qualified_values_are_not_exact(operator):
    spec = {"key": "ki67", "label": "Ki-67", "type": "size"}
    for base, post in [(operator + "1%", "1%"), ("1%", operator + "1%")]:
        result = compare_field(spec, base, post)
        assert (result["baseline"], result["post"]) == (base, post)
        assert result["change"] == "含限定符，待核对"
        assert "Δ" not in result["note"] and operator in result["note"]
    assert compare_field(spec, "1%", "2%")["change"] == "增加"
