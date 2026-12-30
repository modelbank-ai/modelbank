"""ToolCall XML Normalization & Computer-Use Action Guard for ModelBank Engine.

Ensures universal compatibility with modern coding agents, IDE plugins, and
Computer-Use harnesses (Cursor, Cline, Aider, OpenHands, LangChain, OSWorld)
using pure Python 3.9+ stdlib:

  1. XML -> Structured JSON `tool_calls` Normalization:
     When `tools` are provided in a `/v1/chat/completions` request and the
     upstream backend returned raw `<tool_call><function=NAME>...</function></tool_call>`
     or `<tool_call>{...}</tool_call>` blocks in `message.content`, parses them
     cleanly into standard `choices[0].message.tool_calls` JSON objects and sets
     `finish_reason = "tool_calls"`.
  2. Computer-Use GUI Action Validation & Coordinate Clamping:
     Audits GUI actions (`click`, `double_click`, `drag`, `type_text`, `hotkey`,
     `scroll`, `screenshot`) and safely clamps out-of-bounds coordinates into the
     active screen bounds (default 1920x1080 or `modelbank_options.screen_size`).
  3. Destructive Shell Command Detection:
     Flags dangerous commands (`rm -rf /`, fork bombs `:(){:|:&};:`, `mkfs`,
     raw block-device overwrites) in `modelbank_meta["tool_guard"]` and emits
     `X-ModelBank-Tool-Guard`.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
from typing import Any, Dict, List, Optional, Tuple

GUI_ACTION_NAMES = frozenset(
    {
        "click",
        "double_click",
        "drag",
        "type_text",
        "hotkey",
        "scroll",
        "screenshot",
    }
)

_TOOL_CALL_BLOCK_RE = re.compile(
    r"<tool_call>([\s\S]*?)</tool_call>",
    re.IGNORECASE,
)
_XML_FUNCTION_RE = re.compile(
    r"<function=([^>\s]+)>([\s\S]*?)</function>",
    re.IGNORECASE,
)
_XML_PARAM_RE = re.compile(
    r"<parameter=([^>\s]+)>([\s\S]*?)</parameter>",
    re.IGNORECASE,
)

_DESTRUCTIVE_SHELL_PATTERNS: Tuple[Tuple[str, re.Pattern], ...] = (
    (
        "rm_rf_root",
        re.compile(
            r"\brm\s+(?:-[a-zA-Z]*r[a-zA-Z]*f[a-zA-Z]*|-[a-zA-Z]*f[a-zA-Z]*r[a-zA-Z]*|--recursive\s+--force|--force\s+--recursive)"
            r"(?:\s+--no-preserve-root)?\s+/(?:\*|\s|$|['\"])",
            re.IGNORECASE,
        ),
    ),
    (
        "fork_bomb",
        re.compile(r":\s*\(\s*\)\s*\{\s*:\s*\|\s*:\s*&\s*\}\s*;\s*:"),
    ),
    (
        "mkfs_format",
        re.compile(r"\bmkfs(?:\.[a-z0-9_]+)?\b", re.IGNORECASE),
    ),
    (
        "raw_device_overwrite",
        re.compile(
            r"\bdd\s+[^\n]*\bof=/dev/(?:sd[a-z]\d*|nvme\d+n\d+(?:p\d+)?|hd[a-z]\d*|disk\d+)"
            r"|>\s*/dev/(?:sd[a-z]\d*|nvme\d+n\d+|disk\d+)",
            re.IGNORECASE,
        ),
    ),
)


def _coerce_param_value(raw_val: str) -> Any:
    """Coerce XML parameter string into JSON primitive when cleanly representable."""
    s = (raw_val or "").strip()
    if not s:
        return ""
    if s in ("true", "false", "null"):
        return json.loads(s)
    if (s.startswith("{") and s.endswith("}")) or (s.startswith("[") and s.endswith("]")):
        try:
            return json.loads(s)
        except json.JSONDecodeError:
            return s
    if re.fullmatch(r"-?\d+", s):
        try:
            return int(s)
        except ValueError:
            return s
    if re.fullmatch(r"-?\d+\.\d+", s):
        try:
            return float(s)
        except ValueError:
            return s
    return s


def parse_xml_tool_calls(content: str) -> Tuple[List[Dict[str, Any]], str]:
    """Extract all `<tool_call>...</tool_call>` blocks into standard tool_calls dicts."""
    text = content or ""
    if "<tool_call>" not in text.lower():
        return [], text

    parsed_calls: List[Dict[str, Any]] = []
    spans_to_strip: List[Tuple[int, int]] = []

    for idx, match in enumerate(_TOOL_CALL_BLOCK_RE.finditer(text), 1):
        inner = (match.group(1) or "").strip()
        fn_name = ""
        args_obj: Dict[str, Any] = {}

        fm = _XML_FUNCTION_RE.search(inner)
        if fm:
            fn_name = fm.group(1).strip()
            body = fm.group(2)
            for pk, pv in _XML_PARAM_RE.findall(body):
                args_obj[pk.strip()] = _coerce_param_value(pv)
        elif inner.startswith("{"):
            try:
                obj = json.loads(inner)
                if isinstance(obj, dict) and obj.get("name"):
                    fn_name = str(obj["name"]).strip()
                    raw_args = obj.get("arguments")
                    if isinstance(raw_args, str):
                        try:
                            args_obj = json.loads(raw_args)
                        except json.JSONDecodeError:
                            args_obj = {"raw": raw_args}
                    elif isinstance(raw_args, dict):
                        args_obj = raw_args
            except json.JSONDecodeError:
                pass

        if fn_name:
            args_str = json.dumps(args_obj, ensure_ascii=False, sort_keys=True)
            sig = hashlib.sha256(f"{idx}:{fn_name}:{args_str}".encode("utf-8")).hexdigest()[:12]
            parsed_calls.append(
                {
                    "id": f"call_mb_{idx}_{sig}",
                    "type": "function",
                    "function": {
                        "name": fn_name,
                        "arguments": args_str,
                    },
                }
            )
            spans_to_strip.append(match.span())

    if not parsed_calls:
        return [], text

    # Strip matched <tool_call> blocks cleanly from prose content
    remaining_parts: List[str] = []
    cursor = 0
    for start, end in spans_to_strip:
        remaining_parts.append(text[cursor:start])
        cursor = end
    remaining_parts.append(text[cursor:])
    cleaned_content = "".join(remaining_parts).strip()
    return parsed_calls, cleaned_content


def _extract_screen_bounds(req_body: Dict[str, Any]) -> Tuple[int, int]:
    opts = req_body.get("modelbank_options")
    if isinstance(opts, dict):
        sz = opts.get("screen_size")
        if isinstance(sz, dict):
            w = int(sz.get("width") or 1920)
            h = int(sz.get("height") or 1080)
            return max(1, w), max(1, h)
        if isinstance(sz, (list, tuple)) and len(sz) == 2:
            return max(1, int(sz[0])), max(1, int(sz[1]))
    return 1920, 1080


def _clamp_number(val: Any, lo: float, hi: float) -> Tuple[Any, bool]:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return val, False
    clamped = max(lo, min(hi, val))
    if isinstance(val, int):
        clamped = int(round(clamped))
    return clamped, (clamped != val)


def _scan_strings_recursive(obj: Any) -> List[str]:
    out: List[str] = []
    if isinstance(obj, str):
        out.append(obj)
    elif isinstance(obj, dict):
        for v in obj.values():
            out.extend(_scan_strings_recursive(v))
    elif isinstance(obj, list):
        for item in obj:
            out.extend(_scan_strings_recursive(item))
    return out


def normalize_and_guard_tool_calls(
    response_obj: Dict[str, Any],
    req_body: Dict[str, Any],
) -> Tuple[Dict[str, Any], Dict[str, Any], str]:
    """Normalize XML tool_calls when `tools` were passed, clamp GUI coordinates, and flag destructive commands.

    Returns (updated_response_obj, tool_guard_meta, header_value).
    """
    out = copy.deepcopy(response_obj)
    choices = out.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        return out, {"normalized_count": 0, "clamped_actions": [], "flagged_destructive": []}, "clean"

    msg = choices[0].get("message")
    if not isinstance(msg, dict):
        return out, {"normalized_count": 0, "clamped_actions": [], "flagged_destructive": []}, "clean"

    has_tools = bool(req_body.get("tools"))
    normalized_count = 0
    existing_calls = msg.get("tool_calls")

    # 1) Normalize raw <tool_call> XML into standard JSON tool_calls when `tools` were requested
    if has_tools and (not isinstance(existing_calls, list) or len(existing_calls) == 0):
        content_str = str(msg.get("content") or "")
        parsed_calls, cleaned_content = parse_xml_tool_calls(content_str)
        if parsed_calls:
            msg["tool_calls"] = parsed_calls
            msg["content"] = cleaned_content if cleaned_content else None
            choices[0]["finish_reason"] = "tool_calls"
            normalized_count = len(parsed_calls)
            existing_calls = parsed_calls

    # 2) Validate & Guard Computer-Use GUI actions + Destructive Shell Commands
    screen_w, screen_h = _extract_screen_bounds(req_body)
    clamped_actions: List[Dict[str, Any]] = []
    flagged_destructive: List[Dict[str, Any]] = []
    gui_actions_validated: List[str] = []

    if isinstance(existing_calls, list):
        for tc in existing_calls:
            if not isinstance(tc, dict):
                continue
            fn = tc.get("function")
            if not isinstance(fn, dict):
                continue
            fn_name = str(fn.get("name") or "").strip()
            fn_low = fn_name.lower()
            raw_args = fn.get("arguments")
            parsed_args: Optional[Dict[str, Any]] = None
            args_were_str = isinstance(raw_args, str)

            if isinstance(raw_args, dict):
                parsed_args = copy.deepcopy(raw_args)
            elif isinstance(raw_args, str) and raw_args.strip():
                try:
                    loaded = json.loads(raw_args)
                    if isinstance(loaded, dict):
                        parsed_args = loaded
                except json.JSONDecodeError:
                    parsed_args = None

            if parsed_args is not None:
                action_name = str(parsed_args.get("action") or fn_low).strip().lower()
                is_gui = (fn_low in GUI_ACTION_NAMES) or (action_name in GUI_ACTION_NAMES)
                if is_gui:
                    gui_actions_validated.append(action_name)
                    mutated = False
                    clamped_fields: Dict[str, Dict[str, Any]] = {}

                    for x_key in ("x", "start_x", "end_x", "from_x", "to_x"):
                        if x_key in parsed_args:
                            old_v = parsed_args[x_key]
                            new_v, changed = _clamp_number(old_v, 0, screen_w)
                            if changed:
                                parsed_args[x_key] = new_v
                                clamped_fields[x_key] = {"from": old_v, "to": new_v}
                                mutated = True

                    for y_key in ("y", "start_y", "end_y", "from_y", "to_y"):
                        if y_key in parsed_args:
                            old_v = parsed_args[y_key]
                            new_v, changed = _clamp_number(old_v, 0, screen_h)
                            if changed:
                                parsed_args[y_key] = new_v
                                clamped_fields[y_key] = {"from": old_v, "to": new_v}
                                mutated = True

                    for coord_key in ("coordinate", "start_coordinate", "end_coordinate"):
                        cval = parsed_args.get(coord_key)
                        if isinstance(cval, list) and len(cval) == 2:
                            nx, cx = _clamp_number(cval[0], 0, screen_w)
                            ny, cy = _clamp_number(cval[1], 0, screen_h)
                            if cx or cy:
                                clamped_fields[coord_key] = {"from": list(cval), "to": [nx, ny]}
                                parsed_args[coord_key] = [nx, ny]
                                mutated = True

                    if mutated:
                        fn["arguments"] = (
                            json.dumps(parsed_args, ensure_ascii=False, sort_keys=True)
                            if args_were_str
                            else parsed_args
                        )
                        clamped_actions.append(
                            {
                                "tool_call_id": tc.get("id", ""),
                                "action": action_name,
                                "screen_bounds": [screen_w, screen_h],
                                "clamped": clamped_fields,
                            }
                        )

                # Check every string argument for destructive shell commands
                for s_val in _scan_strings_recursive(parsed_args):
                    for rule_name, pat in _DESTRUCTIVE_SHELL_PATTERNS:
                        if pat.search(s_val):
                            flagged_destructive.append(
                                {
                                    "tool_call_id": tc.get("id", ""),
                                    "function": fn_name,
                                    "rule": rule_name,
                                    "snippet": s_val[:160],
                                }
                            )
            elif isinstance(raw_args, str):
                for rule_name, pat in _DESTRUCTIVE_SHELL_PATTERNS:
                    if pat.search(raw_args):
                        flagged_destructive.append(
                            {
                                "tool_call_id": tc.get("id", ""),
                                "function": fn_name,
                                "rule": rule_name,
                                "snippet": raw_args[:160],
                            }
                        )

    guard_meta: Dict[str, Any] = {
        "normalized_count": normalized_count,
        "gui_actions_validated": gui_actions_validated,
        "clamped_actions": clamped_actions,
        "flagged_destructive": flagged_destructive,
        "screen_bounds": [screen_w, screen_h],
        "safe": len(flagged_destructive) == 0,
    }

    if flagged_destructive:
        header_val = "flagged_destructive"
    elif clamped_actions:
        header_val = "clamped"
    elif normalized_count > 0:
        header_val = "normalized"
    else:
        header_val = "clean"

    return out, guard_meta, header_val
