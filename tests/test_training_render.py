"""training/sft.py: what reaches the trainer, checked without a GPU."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml

from training import sft

CONFIGS = Path("training/configs")
TOOL = {
    "name": "list-events",
    "description": "List events",
    "input_schema": {"type": "object", "properties": {"namespace": {"type": "string"}}},
}


class FakeTokenizer:
    """Renders tool calls the way Qwen3.5's template does; one token per word."""

    def apply_chat_template(self, messages: list[dict[str, Any]], *, tools: Any, **_: Any) -> str:
        self.tools = tools
        return " ".join(
            f"<parameter={k}>\n{v}\n</parameter>"
            for m in messages
            for tc in m.get("tool_calls") or []
            for k, v in tc["function"]["arguments"].items()
        )

    def __call__(self, text: str, **_: Any) -> dict[str, list[str]]:
        return {"input_ids": text.split()}


def _record(arguments: dict[str, Any]) -> dict[str, Any]:
    call = {"function": {"name": "list-events", "arguments": json.dumps(arguments)}}
    return {
        "trajectory_id": "t1",
        "tools": [TOOL],
        "messages": [{"role": "assistant", "content": "", "tool_calls": [call]}],
    }


def test_tools_are_rendered_in_the_serving_format_only_when_asked() -> None:
    tok, record = FakeTokenizer(), _record({"namespace": "x"})
    sft._render_text(tok, record, dictify_args=True, tools_in_prompt=False)
    assert tok.tools is None
    sft._render_text(tok, record, dictify_args=True, tools_in_prompt=True)
    function = {k: TOOL[k] for k in ("name", "description")} | {"parameters": TOOL["input_schema"]}
    assert tok.tools == [{"type": "function", "function": function}]


def test_none_argument_is_refused() -> None:
    with pytest.raises(ValueError, match="None tool argument"):
        sft._render_text(
            FakeTokenizer(), _record({"limit": None}), dictify_args=True, tools_in_prompt=False
        )


def test_row_over_the_limit_is_refused() -> None:
    sft._check_lengths(FakeTokenizer(), ["a b c"], 3)
    with pytest.raises(ValueError, match="1 rows exceed"):
        sft._check_lengths(FakeTokenizer(), ["a b c", "a b c d"], 3)


def test_missing_dataset_source_is_refused() -> None:
    with pytest.raises(FileNotFoundError):
        sft._load_trajectory_dataset({"dataset": {"sources": ["data/seed/nope.jsonl"]}})


def test_cycle_2_arms_differ_only_in_the_tools_switch() -> None:
    control, tools = (
        yaml.safe_load((CONFIGS / f"kubelm-qwen3.5-0.8b-c2-{arm}.yaml").read_text())
        for arm in ("control", "tools")
    )
    assert control["dataset"].pop("tools_in_prompt") is False
    assert tools["dataset"].pop("tools_in_prompt") is True
    assert control == tools
