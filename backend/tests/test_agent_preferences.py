import pytest
from pydantic import ValidationError

from app.auth import Actor
from app.breast_agent.llm import style_prompt
from app.breast_memory.contracts import Preferences



def test_preferences_are_private_and_resettable(tmp_path, monkeypatch):
    from app.breast_memory.service import preferences
    from app.breast_memory.contracts import Preferences
    monkeypatch.setenv("AGENT_MEMORY_PATH", str(tmp_path / "memory.db"))
    monkeypatch.setenv("AGENT_MEMORY_ENABLED", "1")
    actor = Actor("a", "patient")
    prefs = Preferences(tone="warm", length="short", habits=["plain", "polite"])
    preferences(actor, prefs)
    assert preferences(actor) == prefs
    assert preferences(Actor("b", "patient")) == Preferences()
    assert preferences(Actor("a", "clinician")) == Preferences()
    prompt = style_prompt("base", preferences(actor))
    assert prompt.startswith("base") and "温和" in prompt and "日常用语" in prompt and "短句" in prompt
    preferences(actor, Preferences())
    assert preferences(actor) == Preferences()


@pytest.mark.parametrize("invalid", [dict(tone="ignore"), dict(habits=["abc"]), dict(owner="other")])
def test_reject_custom_instructions(invalid):
    with pytest.raises(ValidationError):
        Preferences(**invalid)
