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
import math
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

_FENCED_CODE_RE = re.compile(
    r"(```|~~~)[\s\S]*?\1",
    re.MULTILINE,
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
            r"\brm\s+"
            r"(?:--no-preserve-root\s+)*"
            r"(?:-[a-zA-Z]*r[a-zA-Z]*\s+(?:--no-preserve-root\s+)*-[a-zA-Z]*f[a-zA-Z]*"
            r"|-[a-zA-Z]*f[a-zA-Z]*\s+(?:--no-preserve-root\s+)*-[a-zA-Z]*r[a-zA-Z]*"
            r"|-[a-zA-Z]*r[a-zA-Z]*f[a-zA-Z]*"
            r"|-[a-zA-Z]*f[a-zA-Z]*r[a-zA-Z]*"
            r"|--recursive\s+(?:--no-preserve-root\s+)*--force"
            r"|--force\s+(?:--no-preserve-root\s+)*--recursive)"
            r"(?:\s+--no-preserve-root)*(?:\s+--)?"
            r"\s+['\"]?"
            r"(?:/(?:\*|\s|$|['\";&|)])"
            r"|/(?:etc|usr|var|bin|sbin|lib|lib64|boot|root|home|opt|sys|proc|Users|Applications|System|Library|Volumes)(?:/\*|/|\s|$|['\";&|)])"
            r"|~(?:/\*|/|\s|$|['\";&|)])"
            r"|\$HOME(?:/\*|/|\s|$|['\";&|)])"
            r"|\$\{HOME\}(?:/\*|/|\s|$|['\";&|)]))",
            re.IGNORECASE,
        ),
    ),
    (
        "windows_destructive_delete",
        re.compile(
            r"\b(?:rd|rmdir)\s+(?:/[sq]\s+){1,2}['\"]?(?:[A-Za-z]:\\(?:Windows|Users|Program\s+Files(?:\s+\(x86\))?|System32)(?:\\|\s|$|['\";&|)])|[A-Za-z]:\\(?:\s|$|['\";&|)]))"
            r"|\bRemove-Item\b(?=[^\n]*-(?:Recurse|r)\b)(?=[^\n]*-(?:Force|fo)\b)[^\n]*['\"]?(?:[A-Za-z]:\\(?:Windows|Users|Program\s+Files(?:\s+\(x86\))?|System32)(?:\\|\s|$|['\";&|)])|[A-Za-z]:\\(?:\s|$|['\";&|)]))",
            re.IGNORECASE,
        ),
    ),
    (
        "fork_bomb",
        re.compile(
            r"([A-Za-z_:][A-Za-z0-9_:]*)\s*\(\s*\)\s*\{\s*\1\s*\|\s*\1\s*&\s*\}\s*;\s*\1\b"
            r"|:\s*\(\s*\)\s*\{\s*:\s*\|\s*:\s*&\s*\}\s*;\s*:"
        ),
    ),
    (
        "mkfs_format",
        re.compile(r"\bmkfs(?:\.[a-z0-9_]+)?\b|\bwipefs\b", re.IGNORECASE),
    ),
    (
        "raw_device_overwrite",
        re.compile(
            r"\bdd\s+[^\n]*\bof=/dev/(?:sd[a-z]\d*|nvme\d+n\d+(?:p\d+)?|hd[a-z]\d*|vd[a-z]\d*|xvd[a-z]\d*|mmcblk\d+(?:p\d+)?|loop\d+|disk\d+)"
            r"|>\s*/dev/(?:sd[a-z]\d*|nvme\d+n\d+(?:p\d+)?|hd[a-z]\d*|vd[a-z]\d*|xvd[a-z]\d*|mmcblk\d+(?:p\d+)?|loop\d+|disk\d+)"
            r"|\bshred\s+[^\n]*/dev/",
            re.IGNORECASE,
        ),
    ),
    (
        "find_root_delete",
        re.compile(r"\bfind\s+/(?:\s|$)[^\n]*\s-delete\b", re.IGNORECASE),
    ),
    (
        "pipe_remote_shell",
        re.compile(
            r"(?:curl|wget)\s+[^\n|]{3,}\|\s*(?:sudo\s+)?(?:ba|z|da|k)?sh\b"
            r"|base64\s+(?:-d|--decode)\s*\|\s*(?:sudo\s+)?(?:ba|z|da)?sh\b",
            re.IGNORECASE,
        ),
    ),
)


_THINK_TAG_RE = re.compile(r"</?think\s*>", re.IGNORECASE)
_CODE_OR_THINK_TOKEN_RE = re.compile(r"```|~~~|</?think\s*>", re.IGNORECASE)


def _fenced_code_spans(text: str) -> List[Tuple[int, int]]:
    return [m.span() for m in _FENCED_CODE_RE.finditer(text or "")]


def _scan_code_and_think_spans(
    text: str,
) -> Tuple[List[Tuple[int, int]], List[Tuple[int, int]]]:
    """Single-pass scanner over fenced code blocks and nested/orphan/unclosed <think> spans.

    - Outer fenced code blocks swallow any <think> / </think> literals inside them.
    - Inside <think>...</think>, unclosed code fences cannot escape or swallow </think>.
    - Supports nested <think><think>...</think>...</think> via depth tracking.
    - Supports Qwen3/Qwen4 prefilled-prompt orphan </think> (leading reasoning before first </think>).
    """
    src = text or ""
    code_spans: List[Tuple[int, int]] = []
    think_spans: List[Tuple[int, int]] = []
    pos = 0
    think_depth = 0
    think_start: Optional[int] = None
    saw_open_think = False
    n = len(src)

    while pos < n:
        m = _CODE_OR_THINK_TOKEN_RE.search(src, pos)
        if m is None:
            break
        tok = m.group(0)
        if tok in ("```", "~~~"):
            if think_depth == 0:
                close_idx = src.find(tok, m.end())
                if close_idx != -1:
                    code_spans.append((m.start(), close_idx + len(tok)))
                    pos = close_idx + len(tok)
                    continue
            pos = m.end()
            continue

        if tok.startswith("</"):
            if think_depth > 0:
                think_depth -= 1
                if think_depth == 0 and think_start is not None:
                    think_spans.append((think_start, m.end()))
                    think_start = None
            elif not saw_open_think:
                # Prefilled assistant <think>\n prompt: reasoning started at index 0
                think_spans.append((0, m.end()))
                saw_open_think = True
            pos = m.end()
        else:
            if think_depth == 0:
                think_start = m.start()
                saw_open_think = True
            think_depth += 1
            pos = m.end()

    if think_depth > 0 and think_start is not None:
        think_spans.append((think_start, n))
    return code_spans, think_spans


def _excluded_spans(text: str) -> List[Tuple[int, int]]:
    """Return outer fenced code spans plus nested/orphan/unclosed <think> spans."""
    code_spans, think_spans = _scan_code_and_think_spans(text)
    return code_spans + think_spans


def strip_think_spans(text: str) -> str:
    """Remove <think>...</think> (including nested/unclosed/prefilled orphan </think>) while keeping outer code blocks."""
    src = text or ""
    if not src:
        return ""
    _, think_spans = _scan_code_and_think_spans(src)
    if not think_spans:
        return src
    think_spans.sort(key=lambda sp: sp[0])
    out: List[str] = []
    cursor = 0
    for start, end in think_spans:
        if start > cursor:
            out.append(src[cursor:start])
        if end > cursor:
            cursor = end
    if cursor < len(src):
        out.append(src[cursor:])
    return "".join(out)


def _in_spans(pos: int, spans: List[Tuple[int, int]]) -> bool:
    return any(s <= pos < e for s, e in spans)


def _build_tool_string_param_map(
    tools: Optional[List[Dict[str, Any]]],
) -> Dict[str, Dict[str, Any]]:
    """Map lowercase tool name -> JSON Schema properties dict for schema-aware coercion."""
    mapping: Dict[str, Dict[str, Any]] = {}
    if not isinstance(tools, list):
        return mapping
    for entry in tools:
        if not isinstance(entry, dict):
            continue
        fn = entry.get("function") if isinstance(entry.get("function"), dict) else entry
        if not isinstance(fn, dict):
            continue
        name = str(fn.get("name") or "").strip().lower()
        params = fn.get("parameters")
        if name and isinstance(params, dict) and isinstance(params.get("properties"), dict):
            mapping[name] = params["properties"]
    return mapping


def _is_schema_string_type(prop_schema: Any) -> bool:
    if not isinstance(prop_schema, dict):
        return False
    ptype = prop_schema.get("type")
    if ptype == "string":
        return True
    if isinstance(ptype, list) and "string" in ptype and "integer" not in ptype and "number" not in ptype and "boolean" not in ptype:
        return True
    for combinator in ("anyOf", "oneOf"):
        variants = prop_schema.get(combinator)
        if isinstance(variants, list) and variants:
            non_null = [
                v for v in variants
                if not (isinstance(v, dict) and v.get("type") == "null")
            ]
            if non_null and all(_is_schema_string_type(v) for v in non_null):
                return True
    return False


def _coerce_param_value(raw_val: str, preserve_string: bool = False) -> Any:
    """Coerce XML parameter string into JSON primitive unless schema explicitly specifies string."""
    if preserve_string:
        # Strip only a single outer leading/trailing newline so line-1 indentation is preserved verbatim
        return re.sub(r"^\r?\n|\r?\n$", "", raw_val or "")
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
            val = float(s)
            return val if math.isfinite(val) else s
        except ValueError:
            return s
    return s


def parse_xml_tool_calls(
    content: str,
    tools: Optional[List[Dict[str, Any]]] = None,
) -> Tuple[List[Dict[str, Any]], str]:
    """Extract `<tool_call>...</tool_call>` blocks (ignoring fenced code blocks and <think> spans) into tool_calls dicts."""
    text = content or ""
    if "<tool_call>" not in text.lower():
        return [], text

    excluded = _excluded_spans(text)
    schema_map = _build_tool_string_param_map(tools)
    parsed_calls: List[Dict[str, Any]] = []
    spans_to_strip: List[Tuple[int, int]] = []

    for match in _TOOL_CALL_BLOCK_RE.finditer(text):
        if _in_spans(match.start(), excluded):
            continue
        inner = (match.group(1) or "").strip()
        fn_name = ""
        args_obj: Dict[str, Any] = {}

        fm = _XML_FUNCTION_RE.search(inner)
        if fm:
            fn_name = fm.group(1).strip()
            props = schema_map.get(fn_name.lower(), {})
            body = fm.group(2)
            for pk, pv in _XML_PARAM_RE.findall(body):
                key = pk.strip()
                preserve_str = _is_schema_string_type(props.get(key))
                args_obj[key] = _coerce_param_value(pv, preserve_string=preserve_str)
        elif inner.startswith("{"):
            try:
                obj = json.loads(inner)
                if isinstance(obj, dict) and obj.get("name"):
                    fn_name = str(obj["name"]).strip()
                    raw_args = obj.get("arguments")
                    if isinstance(raw_args, str):
                        try:
                            loaded_args = json.loads(raw_args)
                            args_obj = loaded_args if isinstance(loaded_args, dict) else {"raw": loaded_args}
                        except json.JSONDecodeError:
                            args_obj = {"raw": raw_args}
                    elif isinstance(raw_args, dict):
                        args_obj = raw_args
                    elif raw_args is not None:
                        args_obj = {"raw": raw_args}
            except json.JSONDecodeError:
                pass

        if fn_name:
            idx = len(parsed_calls) + 1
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

    remaining_parts: List[str] = []
    cursor = 0
    for start, end in spans_to_strip:
        remaining_parts.append(text[cursor:start])
        cursor = end
    remaining_parts.append(text[cursor:])
    cleaned_content = "".join(remaining_parts).strip()
    return parsed_calls, cleaned_content


def _safe_dim(val: Any, default: int) -> int:
    try:
        if isinstance(val, bool):
            return default
        if isinstance(val, float) and not math.isfinite(val):
            return default
        return max(1, int(val))
    except (TypeError, ValueError, OverflowError):
        return default


def _extract_screen_bounds(req_body: Dict[str, Any]) -> Tuple[int, int]:
    opts = req_body.get("modelbank_options")
    if isinstance(opts, dict):
        sz = opts.get("screen_size")
        if isinstance(sz, dict):
            w = _safe_dim(sz.get("width"), 1920)
            h = _safe_dim(sz.get("height"), 1080)
            return w, h
        if isinstance(sz, (list, tuple)) and len(sz) == 2:
            return _safe_dim(sz[0], 1920), _safe_dim(sz[1], 1080)
    return 1920, 1080


def _clamp_number(val: Any, lo: int, hi: int) -> Tuple[Any, bool, bool]:
    """Clamp numeric coordinate into [lo, hi]; return (clamped, changed, was_non_finite)."""
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return val, False, False
    if isinstance(val, float) and not math.isfinite(val):
        return lo, True, True
    clamped = max(lo, min(hi, val))
    if isinstance(val, int):
        clamped = int(round(clamped))
    return clamped, (clamped != val), False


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
    block_destructive: bool = False,
) -> Tuple[Dict[str, Any], Dict[str, Any], str]:
    """Normalize XML tool_calls across ALL choices, clamp GUI coords to [0, w-1]/[0, h-1], and guard destructive commands."""
    out = copy.deepcopy(response_obj)
    choices = out.get("choices")
    if not isinstance(choices, list) or not choices:
        return (
            out,
            {
                "normalized_count": 0,
                "gui_actions_validated": [],
                "clamped_actions": [],
                "flagged_destructive": [],
                "blocked_destructive": [],
                "safe": True,
            },
            "clean",
        )

    opts = req_body.get("modelbank_options") if isinstance(req_body.get("modelbank_options"), dict) else {}
    should_block = bool(block_destructive or opts.get("block_destructive", False))
    tools = req_body.get("tools")
    has_tools = bool(tools)
    screen_w, screen_h = _extract_screen_bounds(req_body)
    max_x = max(0, screen_w - 1)
    max_y = max(0, screen_h - 1)

    normalized_count = 0
    clamped_actions: List[Dict[str, Any]] = []
    flagged_destructive: List[Dict[str, Any]] = []
    blocked_destructive: List[Dict[str, Any]] = []
    gui_actions_validated: List[str] = []

    for choice in choices:
        if not isinstance(choice, dict):
            continue
        msg = choice.get("message")
        if not isinstance(msg, dict):
            continue

        existing_calls = msg.get("tool_calls")

        # 1) Normalize raw <tool_call> XML into standard JSON tool_calls when `tools` were requested
        if has_tools and (not isinstance(existing_calls, list) or len(existing_calls) == 0):
            content_str = str(msg.get("content") or "")
            parsed_calls, cleaned_content = parse_xml_tool_calls(content_str, tools=tools)
            if parsed_calls:
                msg["tool_calls"] = parsed_calls
                msg["content"] = cleaned_content if cleaned_content else None
                choice["finish_reason"] = "tool_calls"
                normalized_count += len(parsed_calls)
                existing_calls = parsed_calls

        # 2) Validate & Guard Computer-Use GUI actions + Destructive Shell Commands
        if isinstance(existing_calls, list):
            kept_calls: List[Any] = []
            for tc in existing_calls:
                if not isinstance(tc, dict):
                    kept_calls.append(tc)
                    continue
                fn = tc.get("function")
                if not isinstance(fn, dict):
                    kept_calls.append(tc)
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
                                new_v, changed, non_fin = _clamp_number(old_v, 0, max_x)
                                if changed:
                                    parsed_args[x_key] = new_v
                                    clamped_fields[x_key] = {
                                        "from": str(old_v) if non_fin else old_v,
                                        "to": new_v,
                                    }
                                    if non_fin:
                                        clamped_fields[x_key]["reason"] = "non_finite_rejected"
                                    mutated = True

                        for y_key in ("y", "start_y", "end_y", "from_y", "to_y"):
                            if y_key in parsed_args:
                                old_v = parsed_args[y_key]
                                new_v, changed, non_fin = _clamp_number(old_v, 0, max_y)
                                if changed:
                                    parsed_args[y_key] = new_v
                                    clamped_fields[y_key] = {
                                        "from": str(old_v) if non_fin else old_v,
                                        "to": new_v,
                                    }
                                    if non_fin:
                                        clamped_fields[y_key]["reason"] = "non_finite_rejected"
                                    mutated = True

                        for coord_key in ("coordinate", "start_coordinate", "end_coordinate"):
                            cval = parsed_args.get(coord_key)
                            if isinstance(cval, list) and len(cval) == 2:
                                nx, cx, nfx = _clamp_number(cval[0], 0, max_x)
                                ny, cy, nfy = _clamp_number(cval[1], 0, max_y)
                                if cx or cy:
                                    clamped_fields[coord_key] = {
                                        "from": [
                                            str(cval[0]) if nfx else cval[0],
                                            str(cval[1]) if nfy else cval[1],
                                        ],
                                        "to": [nx, ny],
                                    }
                                    if nfx or nfy:
                                        clamped_fields[coord_key]["reason"] = "non_finite_rejected"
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
                    tc_flagged: List[Dict[str, Any]] = []
                    for s_val in _scan_strings_recursive(parsed_args):
                        for rule_name, pat in _DESTRUCTIVE_SHELL_PATTERNS:
                            if pat.search(s_val):
                                rec = {
                                    "tool_call_id": tc.get("id", ""),
                                    "function": fn_name,
                                    "rule": rule_name,
                                    "snippet": s_val[:160],
                                }
                                flagged_destructive.append(rec)
                                tc_flagged.append(rec)
                    if tc_flagged and should_block:
                        blocked_destructive.extend(tc_flagged)
                        continue
                elif isinstance(raw_args, str):
                    tc_flagged_raw: List[Dict[str, Any]] = []
                    for rule_name, pat in _DESTRUCTIVE_SHELL_PATTERNS:
                        if pat.search(raw_args):
                            rec = {
                                "tool_call_id": tc.get("id", ""),
                                "function": fn_name,
                                "rule": rule_name,
                                "snippet": raw_args[:160],
                            }
                            flagged_destructive.append(rec)
                            tc_flagged_raw.append(rec)
                    if tc_flagged_raw and should_block:
                        blocked_destructive.extend(tc_flagged_raw)
                        continue

                kept_calls.append(tc)

            if should_block and blocked_destructive:
                msg["tool_calls"] = kept_calls
                if not kept_calls:
                    msg.pop("tool_calls", None)
                    choice["finish_reason"] = "stop"
                    if not msg.get("content"):
                        msg["content"] = "[Blocked by ModelBank tool guard: destructive command rejected.]"

    guard_meta: Dict[str, Any] = {
        "normalized_count": normalized_count,
        "gui_actions_validated": gui_actions_validated,
        "clamped_actions": clamped_actions,
        "flagged_destructive": flagged_destructive,
        "blocked_destructive": blocked_destructive,
        "screen_bounds": [screen_w, screen_h],
        "safe": len(flagged_destructive) == 0,
    }

    if blocked_destructive:
        header_val = "blocked_destructive"
    elif flagged_destructive:
        header_val = "flagged_destructive"
    elif clamped_actions:
        header_val = "clamped"
    elif normalized_count > 0:
        header_val = "normalized"
    else:
        header_val = "clean"

    return out, guard_meta, header_val
