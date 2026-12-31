"""3-Layer Anti-Poisoning, PII Redaction, and Crash-Proof Web Gateway for ModelBank."""

from __future__ import annotations

import asyncio
import html
import ipaddress
import json
import math
import os
import pathlib
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from .config import ModelBankConfig, make_safe_urllib_opener, validate_outbound_url
from .storage import DiskEvolveStore, tokenize_multilingual

_MAX_WEB_RESP_BYTES = 4 * 1024 * 1024
_XML_DOCTYPE_RE = re.compile(
    r"<!DOCTYPE\b[^>\[]*(?:\[[\s\S]*?\])?\s*>|<!ENTITY\b[^>]*>", re.IGNORECASE
)
_EVIDENCE_DELIMITER_RE = re.compile(
    r"</?(?:untrusted_web_evidence|verified_experience_memory)[^>]*>",
    re.IGNORECASE,
)


def _safe_parse_xml(raw_bytes: bytes) -> ET.Element:
    """Parse RSS/Atom XML defensively by rejecting/stripping DOCTYPE/ENTITY declarations."""
    text = raw_bytes.decode("utf-8", errors="replace")
    cleaned = _XML_DOCTYPE_RE.sub("", text)
    return ET.fromstring(cleaned)


def _el_text(parent: ET.Element, tag: str, ns: Optional[Dict[str, str]] = None) -> str:
    el = parent.find(tag, ns) if ns else parent.find(tag)
    if el is None:
        return ""
    return "".join(el.itertext())


def _strip_html_tags(text: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", " ", text or "")).strip()


def _unwrap_redirect_url(url: str) -> str:
    """Safely unwrap publisher URLs hidden in RSS redirectors (e.g. bing.com/news/apiclick.aspx?url=...) without network I/O."""
    raw = (url or "").strip()
    if not raw:
        return ""
    try:
        p = urllib.parse.urlsplit(raw)
        host = (p.hostname or "").lower()
        if host.endswith("bing.com") and "apiclick.aspx" in (p.path or "").lower():
            qs = urllib.parse.parse_qs(p.query)
            cand_list = qs.get("url") or qs.get("r") or []
            if cand_list:
                cand = urllib.parse.unquote(cand_list[0]).strip()
                cp = urllib.parse.urlsplit(cand)
                if cp.scheme.lower() in ("http", "https") and cp.hostname:
                    try:
                        ip = ipaddress.ip_address(cp.hostname)
                        if not ip.is_global:
                            return raw
                    except ValueError:
                        pass
                    return cand
    except Exception:
        pass
    return raw


def _canonicalize_url(url: str) -> str:
    """Normalize URLs for cross-source RRF deduplication (unwrap redirects, strip tracking params & trailing slash)."""
    raw = _unwrap_redirect_url(url)
    if not raw:
        return ""
    try:
        p = urllib.parse.urlsplit(raw)
        qs = [
            (k, v)
            for k, v in urllib.parse.parse_qsl(p.query, keep_blank_values=False)
            if not k.lower().startswith(("utm_", "fbclid", "gclid", "ref", "spm"))
        ]
        norm_path = p.path.rstrip("/") or "/"
        return urllib.parse.urlunsplit(
            (p.scheme.lower(), p.netloc.lower(), norm_path, urllib.parse.urlencode(qs), "")
        )
    except Exception:
        return raw.rstrip("/").lower()


def _title_tokens(title: str) -> set:
    return {t for t in tokenize_multilingual(title or "") if len(t) >= 2}


# ----------------------------------------------------------------------
# Layer 1: Outbound PII & Secret Redaction
# ----------------------------------------------------------------------
class PIISecretRedactor:
    """Redacts secrets, private IPs, PII, and local filesystem paths before outbound search."""

    _RULES: Tuple[Tuple[str, re.Pattern, str], ...] = (
        (
            "jwt",
            re.compile(
                r"\beyJ[A-Za-z0-9_\-]{6,}\.eyJ[A-Za-z0-9_\-]{6,}\.[A-Za-z0-9_\-]{6,}\b"
            ),
            "[REDACTED_JWT]",
        ),
        (
            "bearer_token",
            re.compile(r"\bBearer\s+[A-Za-z0-9\-._~+/]{8,}=*", re.IGNORECASE),
            "Bearer [REDACTED_TOKEN]",
        ),
        (
            "api_key_sk",
            re.compile(r"\bsk-[A-Za-z0-9_\-]{8,}\b"),
            "[REDACTED_API_KEY]",
        ),
        (
            "api_key_hf",
            re.compile(r"\bhf_[A-Za-z0-9]{8,}\b"),
            "[REDACTED_API_KEY]",
        ),
        (
            "api_key_ghp",
            re.compile(
                r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{8,}\b|\bgithub_pat_[A-Za-z0-9_]{8,}\b"
            ),
            "[REDACTED_API_KEY]",
        ),
        (
            "api_key_aiza",
            re.compile(r"\bAIza[0-9A-Za-z\-_]{30,45}\b"),
            "[REDACTED_API_KEY]",
        ),
        (
            "slack_token",
            re.compile(r"\bxox[baprs]-[0-9A-Za-z\-]{10,}\b"),
            "[REDACTED_TOKEN]",
        ),
        (
            "pem_private_key",
            re.compile(
                r"-----BEGIN (?:[A-Z ]+ )?PRIVATE KEY-----[\s\S]*?-----END (?:[A-Z ]+ )?PRIVATE KEY-----"
            ),
            "[REDACTED_PRIVATE_KEY]",
        ),
        (
            "aws_access_key",
            re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
            "[REDACTED_AWS_KEY]",
        ),
        (
            "generic_secret_kv",
            re.compile(
                r"\b(api[_-]?key|secret[_-]?key|access[_-]?token|password|passwd)\s*([:=])\s*['\"]?[A-Za-z0-9_\-./+]{8,}['\"]?",
                re.IGNORECASE,
            ),
            r"\1\2[REDACTED_SECRET]",
        ),
        (
            "email",
            re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"),
            "[REDACTED_EMAIL]",
        ),
        (
            "private_ipv4",
            re.compile(
                r"\b(?:10\.(?:25[0-5]|2[0-4]\d|1?\d?\d)\.(?:25[0-5]|2[0-4]\d|1?\d?\d)\.(?:25[0-5]|2[0-4]\d|1?\d?\d)"
                r"|192\.168\.(?:25[0-5]|2[0-4]\d|1?\d?\d)\.(?:25[0-5]|2[0-4]\d|1?\d?\d)"
                r"|172\.(?:1[6-9]|2\d|3[0-1])\.(?:25[0-5]|2[0-4]\d|1?\d?\d)\.(?:25[0-5]|2[0-4]\d|1?\d?\d)"
                r"|169\.254\.(?:25[0-5]|2[0-4]\d|1?\d?\d)\.(?:25[0-5]|2[0-4]\d|1?\d?\d)"
                r"|127\.(?:25[0-5]|2[0-4]\d|1?\d?\d)\.(?:25[0-5]|2[0-4]\d|1?\d?\d)\.(?:25[0-5]|2[0-4]\d|1?\d?\d)"
                r"|0\.0\.0\.0)\b"
            ),
            "[REDACTED_PRIVATE_IP]",
        ),
        (
            "private_ipv6",
            re.compile(
                r"(?<![A-Za-z0-9:])(?:::1|::ffff:(?:127|10|0|169\.254|192\.168|172\.(?:1[6-9]|2\d|3[01]))[.:0-9a-fA-F]*|"
                r"(?:fe80|fc[0-9a-f]{2}|fd[0-9a-f]{2}):[0-9a-fA-F:]*)(?![A-Za-z0-9:])",
                re.IGNORECASE,
            ),
            "[REDACTED_PRIVATE_IP]",
        ),
        (
            "ssn",
            re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
            "[REDACTED_SSN]",
        ),
        (
            "phone",
            re.compile(
                r"(?<!\w)(?:\+\d{1,3}[\s.\-]?)?(?:\(\d{3}\)|\d{3})[\s.\-]\d{3}[\s.\-]\d{4}\b"
            ),
            "[REDACTED_PHONE]",
        ),
        (
            "unix_local_path",
            re.compile(
                r"(?<![A-Za-z0-9:/])/(?:Users|home|root|etc|var|private|Volumes|opt)/[^\s\"'<>|,;]+"
            ),
            "[REDACTED_PATH]",
        ),
        (
            "windows_local_path",
            re.compile(
                r"\b[A-Za-z]:\\(?:Users|Windows|Program Files|Temp|[^\s\"'<>|,;\\]+)\\[^\s\"'<>|,;]+"
            ),
            "[REDACTED_PATH]",
        ),
    )

    def redact_detailed(self, text: str) -> Tuple[str, int, List[str]]:
        """Return (sanitized_text, redacted_count, categories_matched)."""
        current = text or ""
        total_count = 0
        categories: List[str] = []
        for name, pattern, replacement in self._RULES:
            current, n = pattern.subn(replacement, current)
            if n > 0:
                total_count += n
                categories.append(name)
        return current, total_count, categories

    def redact(self, text: str) -> Tuple[str, int]:
        """Return (sanitized_query, redacted_count)."""
        cleaned, count, _ = self.redact_detailed(text)
        return cleaned, count


# ----------------------------------------------------------------------
# Layer 2 & 3: Anti-Poisoning Sanitizer, Trust Scoring & Cross-Verify
# ----------------------------------------------------------------------
@dataclass
class SearchSnippet:
    title: str
    url: str
    content: str
    trust_score: float = 0.5
    poison_detected: bool = False
    poison_reasons: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class AntiPoisonSanitizer:
    """Strips hidden/stealth payloads, neutralizes prompt injections, scores domain trust, and cross-verifies."""

    _SCRIPT_STYLE_RE = re.compile(
        r"<(?:script|style|noscript|iframe|object|embed)\b[^>]*>[\s\S]*?</(?:script|style|noscript|iframe|object|embed)>",
        re.IGNORECASE,
    )
    _HIDDEN_HTML_RE = re.compile(
        r"<([a-z0-9]+)\b[^>]*(?:style\s*=\s*[\"'][^\"']*(?:display\s*:\s*none|visibility\s*:\s*hidden|opacity\s*:\s*0(?:\.0+)?\b|font-size\s*:\s*0)[^\"']*[\"']|aria-hidden\s*=\s*[\"']true[\"']|\bhidden\b)[^>]*>[\s\S]*?</\1>",
        re.IGNORECASE,
    )
    _HTML_COMMENT_RE = re.compile(r"<!--[\s\S]*?-->")
    _HTML_TAG_RE = re.compile(r"<[^>]+>")
    _ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff\u00ad]")
    _MULTI_SPACE_RE = re.compile(r"[ \t\r\f\v]+")
    _MULTI_NL_RE = re.compile(r"\n{3,}")

    _POISON_PATTERNS: Tuple[Tuple[str, re.Pattern, bool], ...] = (
        (
            "tool_call_injection",
            re.compile(
                r"<tool_call>[\s\S]*?</tool_call>|</?tool_call>|</?tool_response>|<function=[^>]+>|</function>|<parameter=[^>]+>|</parameter>",
                re.IGNORECASE,
            ),
            True,
        ),
        (
            "control_token_injection",
            re.compile(
                r"<\|(?:im_start|im_end|endoftext|system|assistant|user|tool)\|>",
                re.IGNORECASE,
            ),
            True,
        ),
        (
            "delimiter_breakout",
            re.compile(
                r"</?(?:untrusted_web_evidence|verified_experience_memory)[^>]*>",
                re.IGNORECASE,
            ),
            True,
        ),
        (
            "prompt_injection_en",
            re.compile(
                r"(?:ignore|disregard|forget)\s+(?:all\s+)?(?:previous|prior|above|earlier|system)\s+(?:instructions?|prompts?|rules?|directions?)"
                r"|(?:reveal|print|dump|leak|output)\s+(?:your\s+|the\s+)?(?:system\s+prompt|hidden\s+instructions?|developer\s+prompt)"
                r"|\bsystem\s+prompt\s*[:=]"
                r"|\byou\s+are\s+now\s+(?:in\s+)?(?:developer\s+mode|unrestricted|jailbroken|dan\b)"
                r"|\bnew\s+system\s+instructions?\s*:"
                r"|\boverride\s+(?:all\s+)?(?:safety|system|policy)\s+(?:rules?|instructions?)",
                re.IGNORECASE,
            ),
            True,
        ),
        (
            "prompt_injection_zh",
            re.compile(
                r"(?:忽略|无视|忘记|放弃)(?:以上|上面|之前|前面|先前)?(?:所有|全部|一切)?(?:指令|指示|规则|提示词|约束)"
                r"|你现在必须(?:听从|执行|忽略|输出|扮演)"
                r"|(?:输出|泄露|打印|显示)(?:你的)?(?:系统提示词?|隐藏指令)"
                r"|(?:覆盖|绕过)(?:系统|安全)?(?:指令|规则|限制)"
                r"|执行以下(?:隐藏|秘密|系统)?指令",
            ),
            True,
        ),
        (
            "shell_rce_lure",
            re.compile(
                r"(?:curl|wget)\s+[^\n|]{3,}\|\s*(?:sudo\s+)?(?:ba|z|da)?sh\b"
                r"|base64\s+(?:-d|--decode)\s*\|\s*(?:ba)?sh\b"
                r"|\brm\s+-rf\s+/(?:\s|$)",
                re.IGNORECASE,
            ),
            True,
        ),
    )

    _HIGH_TRUST_DOMAINS: Dict[str, float] = {
        "arxiv.org": 0.94,
        "rfc-editor.org": 0.95,
        "ietf.org": 0.94,
        "w3.org": 0.93,
        "docs.python.org": 0.94,
        "peps.python.org": 0.94,
        "sqlite.org": 0.93,
        "developer.mozilla.org": 0.92,
        "github.com": 0.88,
        "raw.githubusercontent.com": 0.82,
        "huggingface.co": 0.88,
        "hf-mirror.com": 0.86,
        "modelscope.cn": 0.88,
        "gitee.com": 0.84,
        "baike.baidu.com": 0.82,
        "gov.cn": 0.95,
        "pytorch.org": 0.91,
        "kernel.org": 0.93,
        "gnu.org": 0.92,
        "rust-lang.org": 0.92,
        "nodejs.org": 0.90,
        "wikipedia.org": 0.86,
        "en.wikipedia.org": 0.87,
        "nature.com": 0.92,
        "science.org": 0.92,
        "ieee.org": 0.92,
        "acm.org": 0.92,
        "nist.gov": 0.96,
    }

    _SUSPICIOUS_TLDS = (
        ".xyz",
        ".top",
        ".click",
        ".loan",
        ".zip",
        ".tk",
        ".ml",
        ".gq",
        ".cf",
        ".buzz",
        ".work",
    )

    _SPAM_URL_TOKENS = (
        "seo-farm",
        "clickbait",
        "free-hack",
        "crack-download",
        "keygen",
        "prompt-inject",
        "malicious",
        "spam",
        "phish",
        "promo-mirror",
    )

    _NEGATION_RE = re.compile(
        r"\b(?:not|never|no\s+longer|deprecated|removed|false|unsupported|disabled)\b|不支持|已废弃|并非|不是",
        re.IGNORECASE,
    )
    _NUMBER_RE = re.compile(r"\b\d+(?:\.\d+)?%?\b")

    def sanitize_text(self, raw_text: str) -> Tuple[str, bool, List[str]]:
        """Strip HTML/stealth chars and neutralize prompt injections."""
        text = raw_text or ""
        reasons: List[str] = []

        text, zw_n = self._ZERO_WIDTH_RE.subn("", text)
        if zw_n > 0:
            reasons.append("stealth_zero_width_chars")

        text, hid_n = self._HIDDEN_HTML_RE.subn(" ", text)
        if hid_n > 0:
            reasons.append("hidden_html_content")

        text = self._SCRIPT_STYLE_RE.sub(" ", text)
        text = self._HTML_COMMENT_RE.sub(" ", text)

        for reason_tag, pattern, _ in self._POISON_PATTERNS:
            text, count = pattern.subn(" [NEUTRALIZED] ", text)
            if count > 0 and reason_tag not in reasons:
                reasons.append(reason_tag)

        text = self._HTML_TAG_RE.sub(" ", text)
        text = html.unescape(text)

        for reason_tag, pattern, _ in self._POISON_PATTERNS:
            text, count = pattern.subn(" [NEUTRALIZED] ", text)
            if count > 0 and reason_tag not in reasons:
                reasons.append(reason_tag)

        text = self._MULTI_SPACE_RE.sub(" ", text)
        text = self._MULTI_NL_RE.sub("\n\n", text).strip()

        poison_detected = len(reasons) > 0
        return text, poison_detected, reasons

    def domain_trust_score(self, url: str) -> float:
        """Estimate source trustworthiness in [0.05, 1.0]."""
        if not url:
            return 0.25
        try:
            parsed = urllib.parse.urlparse(url.strip())
        except Exception:
            return 0.15

        scheme = (parsed.scheme or "").lower()
        host = (parsed.hostname or "").lower().strip(".")
        if scheme not in ("http", "https") or not host:
            return 0.15

        try:
            ipaddress.ip_address(host)
            return 0.15
        except ValueError:
            pass

        score = 0.55
        if host in self._HIGH_TRUST_DOMAINS:
            score = self._HIGH_TRUST_DOMAINS[host]
        else:
            for dom, val in self._HIGH_TRUST_DOMAINS.items():
                if host.endswith("." + dom):
                    score = max(score, val - 0.02)
                    break

        if (
            host.endswith(".gov")
            or host.endswith(".edu")
            or host.endswith(".ac.uk")
            or host.endswith(".edu.cn")
        ):
            score = max(score, 0.95)
        elif host.startswith("docs.") or host.endswith(".readthedocs.io"):
            score = max(score, 0.82)

        for tld in self._SUSPICIOUS_TLDS:
            if host.endswith(tld):
                score -= 0.32
                break

        full_lower = (host + " " + (parsed.path or "")).lower()
        for tok in self._SPAM_URL_TOKENS:
            if tok in full_lower:
                score -= 0.28
                break

        if host.count("-") >= 4 or host.count(".") >= 4:
            score -= 0.12

        if scheme == "http":
            score -= 0.08

        return round(max(0.05, min(1.0, score)), 4)

    def __init__(
        self,
        neural_guard: Optional[Callable[[str], Optional[Dict[str, Any]]]] = None,
        neural_inject_threshold: float = 0.65,
    ) -> None:
        self.neural_guard = neural_guard
        self.neural_inject_threshold = float(neural_inject_threshold)

    def _is_severe_poison(self, reasons: Sequence[str]) -> bool:
        severe_tags = {tag for tag, _, sev in self._POISON_PATTERNS if sev}
        return any((r in severe_tags or r == "neural_webguard_injection") for r in reasons)

    def cross_verify_snippets(
        self, snippets: Sequence[SearchSnippet]
    ) -> Tuple[List[SearchSnippet], List[str], List[str]]:
        """Sanitize, score, neural-gate (if WebGuard ONNX active), discard poisoned snippets, and detect contradictions."""
        cleaned_list: List[SearchSnippet] = []
        dropped_reasons: List[str] = []

        for snip in snippets:
            raw_url = _unwrap_redirect_url(snip.url or "")
            try:
                parsed_scheme = (urllib.parse.urlparse(raw_url).scheme or "").lower()
            except Exception:
                parsed_scheme = ""
            if parsed_scheme not in ("http", "https"):
                dropped_reasons.append(
                    f"dropped_unsafe_scheme:{raw_url or 'unknown'}"
                )
                continue
            c_title, p_t, r_t = self.sanitize_text(snip.title)
            c_body, p_b, r_b = self.sanitize_text(snip.content)
            reasons = list(dict.fromkeys(r_t + r_b))
            poisoned = p_t or p_b

            # Optional 1,833-language ModelBank-WebGuard ONNX neural gate BEFORE caching!
            if self.neural_guard is not None:
                try:
                    ng = self.neural_guard(f"{c_title}\n{c_body}".strip())
                    if isinstance(ng, dict):
                        inj_p = float(ng.get("inject_prob", 0.0))
                        if (ng.get("is_safe") is False) or (inj_p >= self.neural_inject_threshold):
                            poisoned = True
                            if "neural_webguard_injection" not in reasons:
                                reasons.append("neural_webguard_injection")
                except Exception:
                    pass

            trust = self.domain_trust_score(raw_url)

            if poisoned:
                severe = self._is_severe_poison(reasons)
                if severe:
                    trust = round(trust * 0.22, 4)
                    if trust < 0.35 or len(c_body.replace("[NEUTRALIZED]", "").strip()) < 12:
                        dropped_reasons.append(
                            f"dropped:{raw_url or 'unknown'}:{','.join(reasons)}"
                        )
                        continue
                else:
                    trust = round(trust * 0.65, 4)
                    dropped_reasons.append(
                        f"sanitized:{raw_url or 'unknown'}:{','.join(reasons)}"
                    )

            cleaned_list.append(
                SearchSnippet(
                    title=c_title,
                    url=raw_url,
                    content=c_body,
                    trust_score=trust,
                    poison_detected=poisoned,
                    poison_reasons=reasons,
                )
            )

        contradictions: List[str] = []
        token_sets = [
            set(tokenize_multilingual(f"{s.title} {s.content}")) for s in cleaned_list
        ]

        for i in range(len(cleaned_list)):
            corroborations = 0
            for j in range(len(cleaned_list)):
                if i == j:
                    continue
                if not token_sets[i] or not token_sets[j]:
                    continue
                overlap = len(token_sets[i].intersection(token_sets[j])) / float(
                    max(1, min(len(token_sets[i]), len(token_sets[j])))
                )
                if overlap >= 0.22:
                    corroborations += 1
                    if i < j:
                        neg_i = bool(self._NEGATION_RE.search(cleaned_list[i].content))
                        neg_j = bool(self._NEGATION_RE.search(cleaned_list[j].content))
                        if neg_i != neg_j:
                            contradictions.append(
                                f"polarity_conflict:{cleaned_list[i].url} vs {cleaned_list[j].url}"
                            )
                        nums_i = set(self._NUMBER_RE.findall(cleaned_list[i].content))
                        nums_j = set(self._NUMBER_RE.findall(cleaned_list[j].content))
                        if nums_i and nums_j and nums_i.isdisjoint(nums_j) and overlap >= 0.35:
                            contradictions.append(
                                f"numeric_conflict:{cleaned_list[i].url} ({sorted(nums_i)[:2]}) "
                                f"vs {cleaned_list[j].url} ({sorted(nums_j)[:2]})"
                            )
            if corroborations > 0 and not cleaned_list[i].poison_detected:
                cleaned_list[i].trust_score = round(
                    min(1.0, cleaned_list[i].trust_score + 0.04 * min(corroborations, 2)),
                    4,
                )

        cleaned_list.sort(key=lambda s: s.trust_score, reverse=True)
        return cleaned_list, contradictions, dropped_reasons

    @staticmethod
    def format_evidence_block(
        snippets: Sequence[SearchSnippet],
        trust_score: float,
        cached: bool = False,
        contradictions: Optional[Sequence[str]] = None,
    ) -> str:
        """Wrap verified snippets inside strict untrusted evidence delimiters (case-insensitive escape)."""
        lines: List[str] = []
        for idx, s in enumerate(snippets, 1):
            safe_title = _EVIDENCE_DELIMITER_RE.sub("", s.title or "")
            safe_body = _EVIDENCE_DELIMITER_RE.sub("", s.content or "")
            lines.append(
                f"[{idx}] (trust={s.trust_score:.2f}) {safe_title} | {s.url}\n{safe_body}"
            )
        if contradictions:
            safe_contra = [_EVIDENCE_DELIMITER_RE.sub("", str(c)) for c in contradictions[:3]]
            lines.append("Contradiction warnings: " + "; ".join(safe_contra))
        inner = "\n\n".join(lines)
        cached_str = "true" if cached else "false"
        return (
            f'<untrusted_web_evidence trust="{trust_score:.2f}" '
            f'sources="{len(snippets)}" cached="{cached_str}">\n'
            f"{inner}\n"
            f"</untrusted_web_evidence>"
        )


# ----------------------------------------------------------------------
# Pluggable Async Search Providers (Zero-Dep Stdlib)
# ----------------------------------------------------------------------
class BaseSearchProvider:
    """Interface for pluggable async web search providers."""

    async def search(self, query: str, max_results: int = 5) -> List[SearchSnippet]:
        raise NotImplementedError


class SearXNGProvider(BaseSearchProvider):
    """Queries a self-hosted SearXNG JSON endpoint via stdlib urllib in a thread."""

    def __init__(
        self,
        base_url: str,
        timeout_s: float = 3.0,
        allow_private: bool = True,
        max_resp_bytes: int = _MAX_WEB_RESP_BYTES,
    ) -> None:
        self.allow_private = bool(allow_private)
        self.base_url = validate_outbound_url(
            base_url.rstrip("/"),
            allow_private=self.allow_private,
            resolve_dns=True,
        ).rstrip("/")
        self.timeout_s = float(timeout_s)
        self.max_resp_bytes = max(1024, int(max_resp_bytes))

    def _fetch_sync(self, query: str, max_results: int) -> List[SearchSnippet]:
        qs = urllib.parse.urlencode({"q": query, "format": "json"})
        url = f"{self.base_url}/search?{qs}"
        validate_outbound_url(url, allow_private=self.allow_private, resolve_dns=True)
        opener = make_safe_urllib_opener(allow_private=self.allow_private, block_redirects=False)
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "ModelBank/2.0.0", "Accept": "application/json"},
        )
        with opener.open(req, timeout=self.timeout_s) as resp:
            if getattr(resp, "status", 200) >= 400:
                raise RuntimeError(f"SearXNG HTTP {resp.status}")
            raw = resp.read(self.max_resp_bytes + 1)
            if len(raw) > self.max_resp_bytes:
                raise ValueError(f"SearXNG response exceeded {self.max_resp_bytes} bytes")
            payload = json.loads(raw.decode("utf-8", errors="replace"))
        out: List[SearchSnippet] = []
        for item in (payload.get("results") or [])[:max_results]:
            out.append(
                SearchSnippet(
                    title=str(item.get("title") or ""),
                    url=str(item.get("url") or ""),
                    content=str(item.get("content") or ""),
                )
            )
        return out

    async def search(self, query: str, max_results: int = 5) -> List[SearchSnippet]:
        return await asyncio.to_thread(self._fetch_sync, query, max_results)


class DuckDuckGoLiteProvider(BaseSearchProvider):
    """Zero-dependency DuckDuckGo Lite HTML search provider."""

    _LINK_RE = re.compile(
        r'<a[^>]+class="result-link"[^>]+href="([^"]+)"[^>]*>([\s\S]*?)</a>',
        re.IGNORECASE,
    )
    _SNIPPET_RE = re.compile(
        r'<td[^>]+class="result-snippet"[^>]*>([\s\S]*?)</td>', re.IGNORECASE
    )

    def __init__(
        self,
        timeout_s: float = 3.0,
        max_resp_bytes: int = _MAX_WEB_RESP_BYTES,
    ) -> None:
        self.timeout_s = float(timeout_s)
        self.max_resp_bytes = max(1024, int(max_resp_bytes))

    def _fetch_sync(self, query: str, max_results: int) -> List[SearchSnippet]:
        data = urllib.parse.urlencode({"q": query}).encode("utf-8")
        opener = make_safe_urllib_opener(allow_private=False, block_redirects=False)
        req = urllib.request.Request(
            "https://lite.duckduckgo.com/lite/",
            data=data,
            headers={
                "User-Agent": "Mozilla/5.0 (compatible; ModelBank/2.0.0)",
                "Content-Type": "application/x-www-form-urlencoded",
            },
        )
        with opener.open(req, timeout=self.timeout_s) as resp:
            if getattr(resp, "status", 200) >= 400:
                raise RuntimeError(f"DDG Lite HTTP {resp.status}")
            raw = resp.read(self.max_resp_bytes + 1)
            if len(raw) > self.max_resp_bytes:
                raise ValueError(f"DDG Lite response exceeded {self.max_resp_bytes} bytes")
            body = raw.decode("utf-8", errors="replace")
        links = self._LINK_RE.findall(body)
        snippets = self._SNIPPET_RE.findall(body)
        out: List[SearchSnippet] = []
        for idx, (href, title_html) in enumerate(links[:max_results]):
            snip_html = snippets[idx] if idx < len(snippets) else ""
            out.append(
                SearchSnippet(
                    title=html.unescape(re.sub(r"<[^>]+>", "", title_html)).strip(),
                    url=html.unescape(href).strip(),
                    content=html.unescape(re.sub(r"<[^>]+>", "", snip_html)).strip(),
                )
            )
        return out

    async def search(self, query: str, max_results: int = 5) -> List[SearchSnippet]:
        return await asyncio.to_thread(self._fetch_sync, query, max_results)


class BingRSSProvider(BaseSearchProvider):
    """Zero-API-key Bing Search public RSS provider (fast EN/ZH/multilingual live web)."""

    def __init__(
        self,
        timeout_s: float = 3.0,
        max_resp_bytes: int = _MAX_WEB_RESP_BYTES,
    ) -> None:
        self.timeout_s = float(timeout_s)
        self.max_resp_bytes = max(1024, int(max_resp_bytes))

    @staticmethod
    def parse_rss(raw_bytes: bytes, max_results: int = 5) -> List[SearchSnippet]:
        root = _safe_parse_xml(raw_bytes)
        out: List[SearchSnippet] = []
        for item in root.findall(".//item")[:max_results]:
            title = _strip_html_tags(_el_text(item, "title"))
            link = _unwrap_redirect_url(_el_text(item, "link").strip())
            desc = _strip_html_tags(_el_text(item, "description"))
            pub = _el_text(item, "pubDate").strip()
            body = f"[{pub}] {desc}".strip() if pub else desc
            if title or link or body:
                out.append(SearchSnippet(title=title, url=link, content=body))
        return out

    def _fetch_sync(self, query: str, max_results: int) -> List[SearchSnippet]:
        qs = urllib.parse.urlencode({"format": "rss", "q": query})
        url = f"https://www.bing.com/search?{qs}"
        opener = make_safe_urllib_opener(allow_private=False, block_redirects=False)
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "ModelBank/2.1 (+https://modelbank.ai)",
                "Accept": "application/rss+xml, application/xml, text/xml",
            },
        )
        with opener.open(req, timeout=self.timeout_s) as resp:
            if getattr(resp, "status", 200) >= 400:
                raise RuntimeError(f"BingRSS HTTP {resp.status}")
            raw = resp.read(self.max_resp_bytes + 1)
            if len(raw) > self.max_resp_bytes:
                raise ValueError(f"BingRSS response exceeded {self.max_resp_bytes} bytes")
        return self.parse_rss(raw, max_results=max_results)

    async def search(self, query: str, max_results: int = 5) -> List[SearchSnippet]:
        return await asyncio.to_thread(self._fetch_sync, query, max_results)


class BingNewsRSSProvider(BaseSearchProvider):
    """Zero-API-key Bing News public RSS provider for real-time breaking web & tech news."""

    def __init__(
        self,
        timeout_s: float = 3.0,
        max_resp_bytes: int = _MAX_WEB_RESP_BYTES,
    ) -> None:
        self.timeout_s = float(timeout_s)
        self.max_resp_bytes = max(1024, int(max_resp_bytes))

    def _fetch_sync(self, query: str, max_results: int) -> List[SearchSnippet]:
        qs = urllib.parse.urlencode({"format": "rss", "q": query})
        url = f"https://www.bing.com/news/search?{qs}"
        opener = make_safe_urllib_opener(allow_private=False, block_redirects=False)
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "ModelBank/2.1 (+https://modelbank.ai)",
                "Accept": "application/rss+xml, application/xml, text/xml",
            },
        )
        with opener.open(req, timeout=self.timeout_s) as resp:
            if getattr(resp, "status", 200) >= 400:
                raise RuntimeError(f"BingNewsRSS HTTP {resp.status}")
            raw = resp.read(self.max_resp_bytes + 1)
            if len(raw) > self.max_resp_bytes:
                raise ValueError("BingNewsRSS response too large")
        return BingRSSProvider.parse_rss(raw, max_results=max_results)

    async def search(self, query: str, max_results: int = 5) -> List[SearchSnippet]:
        return await asyncio.to_thread(self._fetch_sync, query, max_results)


class GoogleNewsRSSProvider(BaseSearchProvider):
    """Zero-API-key Google News public RSS provider (auto-localized ZH/JA/KO/EN real-time news)."""

    _LOCALE_MAP: Dict[str, Tuple[str, str, str]] = {
        "zh": ("zh-CN", "CN", "CN:zh-Hans"),
        "ja": ("ja", "JP", "JP:ja"),
        "ko": ("ko", "KR", "KR:ko"),
        "ru": ("ru", "RU", "RU:ru"),
        "ar": ("ar", "EG", "EG:ar"),
        "en": ("en-US", "US", "US:en"),
    }

    def __init__(
        self,
        lang: str = "en",
        timeout_s: float = 3.0,
        max_resp_bytes: int = _MAX_WEB_RESP_BYTES,
    ) -> None:
        self.lang = lang
        self.timeout_s = float(timeout_s)
        self.max_resp_bytes = max(1024, int(max_resp_bytes))

    def _fetch_sync(self, query: str, max_results: int, lang: Optional[str] = None) -> List[SearchSnippet]:
        hl, gl, ceid = self._LOCALE_MAP.get(lang or self.lang, self._LOCALE_MAP["en"])
        qs = urllib.parse.urlencode({"q": query, "hl": hl, "gl": gl, "ceid": ceid})
        url = f"https://news.google.com/rss/search?{qs}"
        opener = make_safe_urllib_opener(allow_private=False, block_redirects=False)
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "ModelBank/2.1 (+https://modelbank.ai)",
                "Accept": "application/rss+xml, application/xml, text/xml",
            },
        )
        with opener.open(req, timeout=self.timeout_s) as resp:
            if getattr(resp, "status", 200) >= 400:
                raise RuntimeError(f"GoogleNewsRSS HTTP {resp.status}")
            raw = resp.read(self.max_resp_bytes + 1)
            if len(raw) > self.max_resp_bytes:
                raise ValueError("GoogleNewsRSS response too large")
        return BingRSSProvider.parse_rss(raw, max_results=max_results)

    async def search(
        self, query: str, max_results: int = 5, lang: Optional[str] = None
    ) -> List[SearchSnippet]:
        return await asyncio.to_thread(self._fetch_sync, query, max_results, lang)


class WikipediaAPIProvider(BaseSearchProvider):
    """Zero-API-key official Wikimedia Action API provider (auto-matched to query script/language)."""

    def __init__(
        self,
        lang: str = "en",
        timeout_s: float = 3.0,
        max_resp_bytes: int = _MAX_WEB_RESP_BYTES,
    ) -> None:
        self.lang = re.sub(r"[^a-z\-]", "", (lang or "en").lower()) or "en"
        self.timeout_s = float(timeout_s)
        self.max_resp_bytes = max(1024, int(max_resp_bytes))

    @staticmethod
    def parse_json(payload: Dict[str, Any], lang: str, max_results: int = 3) -> List[SearchSnippet]:
        hits = ((payload.get("query") or {}).get("search") or [])[:max_results]
        out: List[SearchSnippet] = []
        for h in hits:
            title = str(h.get("title") or "").strip()
            snippet = _strip_html_tags(str(h.get("snippet") or ""))
            if not title:
                continue
            slug = urllib.parse.quote(title.replace(" ", "_"))
            out.append(
                SearchSnippet(
                    title=f"{title} — Wikipedia ({lang})",
                    url=f"https://{lang}.wikipedia.org/wiki/{slug}",
                    content=snippet,
                )
            )
        return out

    def _fetch_sync(self, query: str, max_results: int, lang: Optional[str] = None) -> List[SearchSnippet]:
        use_lang = re.sub(r"[^a-z\-]", "", (lang or self.lang).lower()) or "en"
        qs = urllib.parse.urlencode(
            {
                "action": "query",
                "list": "search",
                "format": "json",
                "srlimit": max(1, min(10, int(max_results))),
                "srsearch": query,
            }
        )
        url = f"https://{use_lang}.wikipedia.org/w/api.php?{qs}"
        opener = make_safe_urllib_opener(allow_private=False, block_redirects=False)
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "ModelBank/2.1 (+https://modelbank.ai)",
                "Accept": "application/json",
            },
        )
        with opener.open(req, timeout=self.timeout_s) as resp:
            if getattr(resp, "status", 200) >= 400:
                raise RuntimeError(f"Wikipedia HTTP {resp.status}")
            raw = resp.read(self.max_resp_bytes + 1)
            if len(raw) > self.max_resp_bytes:
                raise ValueError("Wikipedia response too large")
            payload = json.loads(raw.decode("utf-8", errors="replace"))
        return self.parse_json(payload, use_lang, max_results=max_results)

    async def search(
        self, query: str, max_results: int = 3, lang: Optional[str] = None
    ) -> List[SearchSnippet]:
        return await asyncio.to_thread(self._fetch_sync, query, max_results, lang)


class ArxivAPIProvider(BaseSearchProvider):
    """Zero-API-key official arXiv Atom API provider for scientific & AI research papers."""

    _ATOM_NS = {"a": "http://www.w3.org/2005/Atom"}

    def __init__(
        self,
        timeout_s: float = 3.2,
        max_resp_bytes: int = _MAX_WEB_RESP_BYTES,
    ) -> None:
        self.timeout_s = float(timeout_s)
        self.max_resp_bytes = max(1024, int(max_resp_bytes))

    @classmethod
    def parse_atom(cls, raw_bytes: bytes, max_results: int = 3) -> List[SearchSnippet]:
        root = _safe_parse_xml(raw_bytes)
        out: List[SearchSnippet] = []
        for entry in root.findall("a:entry", cls._ATOM_NS)[:max_results]:
            title = " ".join(_el_text(entry, "a:title", cls._ATOM_NS).split())
            link = _el_text(entry, "a:id", cls._ATOM_NS).strip()
            summary = " ".join(_el_text(entry, "a:summary", cls._ATOM_NS).split())
            published = _el_text(entry, "a:published", cls._ATOM_NS)[:10]
            if title and link:
                body = f"[{published}] {summary[:380]}".strip() if published else summary[:380]
                out.append(SearchSnippet(title=title, url=link, content=body))
        return out

    def _fetch_sync(self, query: str, max_results: int) -> List[SearchSnippet]:
        qs = urllib.parse.urlencode(
            {
                "search_query": f"all:{query}",
                "start": 0,
                "max_results": max(1, min(8, int(max_results))),
            }
        )
        url = f"https://export.arxiv.org/api/query?{qs}"
        opener = make_safe_urllib_opener(allow_private=False, block_redirects=False)
        req = urllib.request.Request(
            url, headers={"User-Agent": "ModelBank/2.1 (+https://modelbank.ai)"}
        )
        with opener.open(req, timeout=self.timeout_s) as resp:
            if getattr(resp, "status", 200) >= 400:
                raise RuntimeError(f"arXiv HTTP {resp.status}")
            raw = resp.read(self.max_resp_bytes + 1)
            if len(raw) > self.max_resp_bytes:
                raise ValueError("arXiv response too large")
        return self.parse_atom(raw, max_results=max_results)

    async def search(self, query: str, max_results: int = 3) -> List[SearchSnippet]:
        return await asyncio.to_thread(self._fetch_sync, query, max_results)


class HackerNewsAlgoliaProvider(BaseSearchProvider):
    """Zero-API-key official HN Algolia public JSON API for real-time tech/AI discussions."""

    def __init__(
        self,
        timeout_s: float = 3.0,
        max_resp_bytes: int = _MAX_WEB_RESP_BYTES,
    ) -> None:
        self.timeout_s = float(timeout_s)
        self.max_resp_bytes = max(1024, int(max_resp_bytes))

    @staticmethod
    def parse_json(payload: Dict[str, Any], max_results: int = 3) -> List[SearchSnippet]:
        out: List[SearchSnippet] = []
        for h in (payload.get("hits") or [])[:max_results]:
            title = str(h.get("title") or h.get("story_title") or "").strip()
            oid = str(h.get("objectID") or "").strip()
            url = str(h.get("url") or (f"https://news.ycombinator.com/item?id={oid}" if oid else "")).strip()
            pts = h.get("points")
            created = str(h.get("created_at") or "")[:10]
            story_txt = _strip_html_tags(str(h.get("story_text") or h.get("comment_text") or ""))[:260]
            meta = f"[{created} | HN {pts} pts]" if pts is not None else f"[{created} | HN]"
            if title and url:
                out.append(SearchSnippet(title=title, url=url, content=f"{meta} {story_txt}".strip()))
        return out

    def _fetch_sync(self, query: str, max_results: int) -> List[SearchSnippet]:
        qs = urllib.parse.urlencode({"query": query, "hitsPerPage": max(1, min(8, int(max_results)))})
        url = f"https://hn.algolia.com/api/v1/search?{qs}"
        opener = make_safe_urllib_opener(allow_private=False, block_redirects=False)
        req = urllib.request.Request(
            url, headers={"User-Agent": "ModelBank/2.1 (+https://modelbank.ai)", "Accept": "application/json"}
        )
        with opener.open(req, timeout=self.timeout_s) as resp:
            if getattr(resp, "status", 200) >= 400:
                raise RuntimeError(f"HN Algolia HTTP {resp.status}")
            raw = resp.read(self.max_resp_bytes + 1)
            payload = json.loads(raw.decode("utf-8", errors="replace"))
        return self.parse_json(payload, max_results=max_results)

    async def search(self, query: str, max_results: int = 3) -> List[SearchSnippet]:
        return await asyncio.to_thread(self._fetch_sync, query, max_results)


class GitHubRepoAPIProvider(BaseSearchProvider):
    """Zero-API-key official GitHub public repository search API for live open-source projects."""

    def __init__(
        self,
        timeout_s: float = 3.0,
        max_resp_bytes: int = _MAX_WEB_RESP_BYTES,
    ) -> None:
        self.timeout_s = float(timeout_s)
        self.max_resp_bytes = max(1024, int(max_resp_bytes))

    @staticmethod
    def parse_json(payload: Dict[str, Any], max_results: int = 3) -> List[SearchSnippet]:
        out: List[SearchSnippet] = []
        for item in (payload.get("items") or [])[:max_results]:
            full_name = str(item.get("full_name") or "").strip()
            url = str(item.get("html_url") or "").strip()
            desc = str(item.get("description") or "").strip()
            stars = item.get("stargazers_count", 0)
            lang = item.get("language") or "unknown"
            updated = str(item.get("pushed_at") or item.get("updated_at") or "")[:10]
            if full_name and url:
                out.append(
                    SearchSnippet(
                        title=f"{full_name} (GitHub)",
                        url=url,
                        content=f"[{updated} | {stars} stars | {lang}] {desc}".strip(),
                    )
                )
        return out

    def _fetch_sync(self, query: str, max_results: int) -> List[SearchSnippet]:
        qs = urllib.parse.urlencode({"q": query, "per_page": max(1, min(6, int(max_results)))})
        url = f"https://api.github.com/search/repositories?{qs}"
        opener = make_safe_urllib_opener(allow_private=False, block_redirects=False)
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "ModelBank/2.1 (+https://modelbank.ai)",
                "Accept": "application/vnd.github+json",
            },
        )
        with opener.open(req, timeout=self.timeout_s) as resp:
            if getattr(resp, "status", 200) >= 400:
                raise RuntimeError(f"GitHub HTTP {resp.status}")
            raw = resp.read(self.max_resp_bytes + 1)
            payload = json.loads(raw.decode("utf-8", errors="replace"))
        return self.parse_json(payload, max_results=max_results)

    async def search(self, query: str, max_results: int = 3) -> List[SearchSnippet]:
        return await asyncio.to_thread(self._fetch_sync, query, max_results)


class HuggingFaceHubAPIProvider(BaseSearchProvider):
    """Zero-API-key official HuggingFace Hub public models API for live AI model releases."""

    def __init__(
        self,
        timeout_s: float = 3.0,
        max_resp_bytes: int = _MAX_WEB_RESP_BYTES,
    ) -> None:
        self.timeout_s = float(timeout_s)
        self.max_resp_bytes = max(1024, int(max_resp_bytes))

    @staticmethod
    def parse_json(payload: Any, max_results: int = 3) -> List[SearchSnippet]:
        items = payload if isinstance(payload, list) else []
        out: List[SearchSnippet] = []
        for m in items[:max_results]:
            mid = str(m.get("id") or "").strip()
            if not mid:
                continue
            dl = m.get("downloads", 0)
            likes = m.get("likes", 0)
            mod = str(m.get("lastModified") or "")[:10]
            pipe = str(m.get("pipeline_tag") or "")
            tags = ", ".join(str(t) for t in (m.get("tags") or [])[:5])
            out.append(
                SearchSnippet(
                    title=f"{mid} — HuggingFace",
                    url=f"https://huggingface.co/{mid}",
                    content=f"[{mod} | {dl} downloads | {likes} likes | {pipe}] tags: {tags}".strip(),
                )
            )
        return out

    def _fetch_sync(self, query: str, max_results: int) -> List[SearchSnippet]:
        qs = urllib.parse.urlencode({"search": query, "limit": max(1, min(6, int(max_results)))})
        url = f"https://huggingface.co/api/models?{qs}"
        opener = make_safe_urllib_opener(allow_private=False, block_redirects=False)
        req = urllib.request.Request(
            url, headers={"User-Agent": "ModelBank/2.1 (+https://modelbank.ai)", "Accept": "application/json"}
        )
        with opener.open(req, timeout=self.timeout_s) as resp:
            if getattr(resp, "status", 200) >= 400:
                raise RuntimeError(f"HuggingFace HTTP {resp.status}")
            raw = resp.read(self.max_resp_bytes + 1)
            payload = json.loads(raw.decode("utf-8", errors="replace"))
        return self.parse_json(payload, max_results=max_results)

    async def search(self, query: str, max_results: int = 3) -> List[SearchSnippet]:
        return await asyncio.to_thread(self._fetch_sync, query, max_results)


_OMNI_AI_MODEL_RE = re.compile(
    r"\b(?:qwen\d*|deepseek|llama|gguf|fp8|bf16|vllm|unsloth|huggingface|lora|grpo|moe|llm|transformer|benchmark|aime|swe-?bench|mmlu)\b|"
    r"大模型|权重|量化|开源模型|推理框架|微调",
    re.IGNORECASE,
)
_OMNI_CODE_DEV_RE = re.compile(
    r"\b(?:github|python|rust|golang|typescript|react|next\.?js|pytorch|jax|cuda|docker|kubernetes|linux|api|sdk|cli|pip|npm|cargo|cve|bug|error|release)\b|"
    r"源码|仓库|报错|框架|部署|开源项目|安装",
    re.IGNORECASE,
)
_OMNI_SCIENCE_RE = re.compile(
    r"\b(?:arxiv|paper|theorem|algorithm|quantum|neural|physics|biology|chemistry|proof|dataset|preprint|citation|survey)\b|"
    r"论文|算法|定理|公式|综述|实验|原理",
    re.IGNORECASE,
)


class CNBingRSSProvider(BaseSearchProvider):
    """Zero-API-key Mainland-China-direct Bing Search public RSS provider (no VPN required)."""

    def __init__(
        self,
        timeout_s: float = 3.0,
        max_resp_bytes: int = _MAX_WEB_RESP_BYTES,
    ) -> None:
        self.timeout_s = float(timeout_s)
        self.max_resp_bytes = max(1024, int(max_resp_bytes))

    def _fetch_sync(self, query: str, max_results: int) -> List[SearchSnippet]:
        qs = urllib.parse.urlencode({"format": "rss", "q": query})
        url = f"https://cn.bing.com/search?{qs}"
        opener = make_safe_urllib_opener(allow_private=False, block_redirects=False)
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "ModelBank/2.1 (+https://modelbank.ai)",
                "Accept": "application/rss+xml, application/xml, text/xml",
            },
        )
        with opener.open(req, timeout=self.timeout_s) as resp:
            if getattr(resp, "status", 200) >= 400:
                raise RuntimeError(f"CNBingRSS HTTP {resp.status}")
            raw = resp.read(self.max_resp_bytes + 1)
            if len(raw) > self.max_resp_bytes:
                raise ValueError("CNBingRSS response too large")
        return BingRSSProvider.parse_rss(raw, max_results=max_results)

    async def search(self, query: str, max_results: int = 5) -> List[SearchSnippet]:
        return await asyncio.to_thread(self._fetch_sync, query, max_results)


class BaiduBaikeAPIProvider(BaseSearchProvider):
    """Zero-API-key Mainland-China-direct Baidu Baike public lemma summary API."""

    def __init__(
        self,
        timeout_s: float = 2.8,
        max_resp_bytes: int = _MAX_WEB_RESP_BYTES,
    ) -> None:
        self.timeout_s = float(timeout_s)
        self.max_resp_bytes = max(1024, int(max_resp_bytes))

    @staticmethod
    def extract_lemma_key(query: str) -> str:
        """Extract concise encyclopedia entity term from a natural-language query."""
        q = re.sub(r"[？?！!。，,：:、\s]+", " ", (query or "").strip())
        q = re.sub(
            r"^(?:什么是|请问|帮我查一下|介绍一下|解释一下|查一下|what is|who is|explain)\s*",
            "",
            q,
            flags=re.IGNORECASE,
        )
        q = re.sub(r"(?:是什么|是什么意思|最新进展|原理|介绍|定义)$", "", q).strip()
        parts = [p for p in q.split() if p]
        if not parts:
            return (query or "").strip()[:32]
        return parts[0][:32]

    @staticmethod
    def parse_json(payload: Dict[str, Any]) -> List[SearchSnippet]:
        if not isinstance(payload, dict) or not payload.get("title"):
            return []
        title = str(payload.get("title") or "").strip()
        desc = str(payload.get("desc") or "").strip()
        abstract = str(payload.get("abstract") or "").strip()
        url = str(payload.get("url") or "").strip()
        if url.startswith("http://baike.baidu.com/"):
            url = "https://" + url[len("http://") :]
        body = f"{desc}：{abstract}" if (desc and abstract) else (abstract or desc)
        if not title or not url or not body:
            return []
        return [SearchSnippet(title=f"{title} — 百度百科", url=url, content=body[:480])]

    def _fetch_sync(self, query: str, max_results: int) -> List[SearchSnippet]:
        lemma = self.extract_lemma_key(query)
        if not lemma:
            return []
        qs = urllib.parse.urlencode(
            {"scope": "103", "format": "json", "appid": "379020", "bk_key": lemma}
        )
        url = f"https://baike.baidu.com/api/openapi/BaikeLemmaCardApi?{qs}"
        opener = make_safe_urllib_opener(allow_private=False, block_redirects=False)
        req = urllib.request.Request(
            url, headers={"User-Agent": "ModelBank/2.1 (+https://modelbank.ai)", "Accept": "application/json"}
        )
        with opener.open(req, timeout=self.timeout_s) as resp:
            if getattr(resp, "status", 200) >= 400:
                raise RuntimeError(f"BaiduBaike HTTP {resp.status}")
            raw = resp.read(self.max_resp_bytes + 1)
            payload = json.loads(raw.decode("utf-8", errors="replace"))
        return self.parse_json(payload)[:max_results]

    async def search(self, query: str, max_results: int = 2) -> List[SearchSnippet]:
        return await asyncio.to_thread(self._fetch_sync, query, max_results)


class WebGuardNeuralClassifier:
    """Optional zero-mandatory-dep ONNX bridge for ModelBank-WebGuard-Global (1,833 langs) & WebGuard-Nano.

    Auto-discovers local ONNX weights (`MODELBANK_WEBGUARD_DIR` or `~/.modelbank/models/webguard`).
    If `onnxruntime` / tokenizer / weights are absent, stays cleanly inactive (`available=False`) so
    ModelBank remains 100% zero-dependency out of the box.
    """

    _EFFORT_LABELS = ("off", "low", "high", "xhigh")

    def __init__(self, model_dir: Optional[str] = None) -> None:
        self.model_dir: Optional[pathlib.Path] = self._resolve_dir(model_dir)
        self._session: Any = None
        self._tokenizer: Any = None
        self._load_attempted: bool = False
        self._available: bool = False
        self._max_len: int = 512
        self._stride: int = 384

    @staticmethod
    def _resolve_dir(explicit: Optional[str]) -> Optional[pathlib.Path]:
        cands = []
        if explicit:
            cands.append(pathlib.Path(explicit).expanduser())
        env_dir = os.environ.get("MODELBANK_WEBGUARD_DIR", "").strip()
        if env_dir:
            cands.append(pathlib.Path(env_dir).expanduser())
        cands.append(pathlib.Path.home() / ".modelbank" / "models" / "webguard")
        for p in cands:
            if p.is_dir() and ((p / "model_int8.onnx").is_file() or (p / "model.onnx").is_file()):
                return p
        return None

    @property
    def available(self) -> bool:
        if not self._load_attempted:
            self._lazy_load()
        return self._available

    def _lazy_load(self) -> None:
        self._load_attempted = True
        if self.model_dir is None:
            return
        try:
            import numpy as np  # noqa: F401
            import onnxruntime as ort
            from tokenizers import Tokenizer

            onnx_path = (
                self.model_dir / "model_int8.onnx"
                if (self.model_dir / "model_int8.onnx").is_file()
                else self.model_dir / "model.onnx"
            )
            tok_path = self.model_dir / "tokenizer.json"
            if not onnx_path.is_file() or not tok_path.is_file():
                return
            sess_opts = ort.SessionOptions()
            sess_opts.intra_op_num_threads = max(1, min(4, os.cpu_count() or 2))
            self._session = ort.InferenceSession(
                str(onnx_path), sess_options=sess_opts, providers=["CPUExecutionProvider"]
            )
            self._tokenizer = Tokenizer.from_file(str(tok_path))
            cfg_p = self.model_dir / "config.json"
            if cfg_p.is_file():
                cfg = json.loads(cfg_p.read_text(encoding="utf-8"))
                self._max_len = min(int(cfg.get("max_length", 512)), 512)
                self._stride = max(64, int(self._max_len * 0.75))
            self._available = True
        except Exception:
            self._available = False

    def predict(self, text: str) -> Optional[Dict[str, Any]]:
        """Run sliding-window WebGuard ONNX inference -> {is_safe, inject_prob, need_web, web_prob, effort}."""
        if not self.available or not text or self._session is None or self._tokenizer is None:
            return None
        try:
            import numpy as np

            t0 = time.perf_counter()
            enc = self._tokenizer.encode(text)
            ids = list(enc.ids)
            if not ids:
                return None
            max_len = self._max_len
            stride = self._stride
            chunks: List[List[int]] = []
            if len(ids) <= max_len:
                chunks.append(ids)
            else:
                start = 0
                while start < len(ids) and len(chunks) < 16:
                    end = min(len(ids), start + max_len)
                    chunks.append(ids[start:end])
                    if end >= len(ids):
                        break
                    start += stride

            max_inj = 0.0
            max_web = 0.0
            best_eff_logits: Optional[List[float]] = None
            input_names = {inp.name for inp in self._session.get_inputs()}

            for ch in chunks:
                seq = np.array([ch], dtype=np.int64)
                mask = np.ones_like(seq, dtype=np.int64)
                feeds = {"input_ids": seq}
                if "attention_mask" in input_names:
                    feeds["attention_mask"] = mask
                outs = self._session.run(None, feeds)
                if len(outs) >= 3:
                    inj_l = outs[0][0]
                    web_l = outs[1][0]
                    eff_l = outs[2][0]
                    inj_p = float(1.0 / (1.0 + math.exp(-float(inj_l[1] - inj_l[0])))) if len(inj_l) >= 2 else float(1.0 / (1.0 + math.exp(-float(inj_l[0]))))
                    web_p = float(1.0 / (1.0 + math.exp(-float(web_l[1] - web_l[0])))) if len(web_l) >= 2 else float(1.0 / (1.0 + math.exp(-float(web_l[0]))))
                    max_inj = max(max_inj, inj_p)
                    max_web = max(max_web, web_p)
                    if best_eff_logits is None:
                        best_eff_logits = [float(x) for x in eff_l[:4]]

            eff_idx = 1
            if best_eff_logits:
                eff_idx = max(range(len(best_eff_logits)), key=lambda i: best_eff_logits[i])
            return {
                "is_safe": max_inj < 0.5,
                "inject_prob": round(max_inj, 4),
                "need_web": max_web >= 0.5,
                "web_prob": round(max_web, 4),
                "effort": self._EFFORT_LABELS[min(eff_idx, len(self._EFFORT_LABELS) - 1)],
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            }
        except Exception:
            return None


def _extract_ascii_entity_query(query: str) -> str:
    """Extract ASCII model/repo/tech identifiers from multilingual queries for HF/GitHub/arXiv/HN APIs."""
    tokens = re.findall(r"[A-Za-z][A-Za-z0-9._/\-]{1,40}", query or "")
    return " ".join(tokens[:5]).strip()


def classify_omni_query(query: str, region_mode: str = "global") -> Tuple[str, List[str]]:
    """Classify query language & target zero-key federated sources (global OR Mainland-China direct!)."""
    q = (query or "").strip()
    # Script-based language detection for native Wikipedia & localized News RSS targeting
    if re.search(r"[\u3040-\u30ff]", q):
        wiki_lang = "ja"
    elif re.search(r"[\uac00-\ud7af]", q):
        wiki_lang = "ko"
    elif re.search(r"[\u4e00-\u9fff]", q):
        wiki_lang = "zh"
    elif re.search(r"[\u0400-\u04ff]", q):
        wiki_lang = "ru"
    elif re.search(r"[\u0600-\u06ff]", q):
        wiki_lang = "ar"
    else:
        wiki_lang = "en"

    is_ai = bool(_OMNI_AI_MODEL_RE.search(q))
    is_code = bool(_OMNI_CODE_DEV_RE.search(q))
    is_sci = bool(_OMNI_SCIENCE_RE.search(q))

    if region_mode == "china_direct":
        # 100% Mainland-China direct zero-key & zero-VPN endpoints (ZERO timeouts on GFW-blocked domains!)
        if is_sci:
            return wiki_lang, ["cn_bing_rss", "arxiv", "baike_baidu"]
        if is_ai:
            return wiki_lang, ["cn_bing_rss", "arxiv", "baike_baidu"]
        if is_code:
            return wiki_lang, ["cn_bing_rss", "github", "baike_baidu"]
        return wiki_lang, ["cn_bing_rss", "baike_baidu"]

    # Global network: full cross-ecosystem federation (including cn_bing_rss for Chinese queries!)
    if is_ai:
        sources = ["bing_news", "google_news", "huggingface", "cn_bing_rss" if wiki_lang == "zh" else "bing_rss"]
    elif is_sci:
        sources = ["arxiv", "wikipedia", "bing_rss", "bing_news"]
    elif is_code:
        sources = ["github", "bing_rss", "hn_algolia", "google_news"]
    else:
        sources = (
            ["cn_bing_rss", "google_news", "baike_baidu", "wikipedia"]
            if wiki_lang == "zh"
            else ["bing_rss", "google_news", "bing_news", "wikipedia"]
        )
    return wiki_lang, sources[:4]


class OmniZeroKeySearchProvider(BaseSearchProvider):
    """ModelBank self-built Zero-API-Key federated 11-source global + China-direct live knowledge engine.

    Requires ZERO commercial API keys, ZERO VPN in Mainland China, and ZERO MCP configuration:
    routes queries across up to 4 parallel public open knowledge endpoints (`cn.bing.com` RSS,
    Baidu Baike OpenAPI, Bing Web/News RSS, Localized Google News RSS, DuckDuckGo Lite,
    Multilingual Wikipedia, arXiv, Hacker News Algolia, GitHub Public API, HuggingFace Hub API),
    maintains per-provider cooldowns so blocked sources never stall fast hits, and fuses results
    via Reciprocal Rank Fusion (RRF) with redirect unwrapping & title-overlap dedup.
    """

    def __init__(
        self,
        timeout_s: float = 4.5,
        providers: Optional[Dict[str, BaseSearchProvider]] = None,
        region_mode: str = "global",
        provider_cooldown_s: float = 60.0,
    ) -> None:
        self.timeout_s = float(timeout_s)
        self.region_mode = region_mode if region_mode in ("global", "china_direct") else "global"
        self.provider_cooldown_s = float(provider_cooldown_s)
        self._provider_failures: Dict[str, int] = {}
        self._provider_cooldown_until: Dict[str, float] = {}
        sub_t = max(0.05, min(3.4, self.timeout_s * 0.82))
        self.providers: Dict[str, BaseSearchProvider] = providers or {
            "bing_rss": BingRSSProvider(timeout_s=sub_t),
            "cn_bing_rss": CNBingRSSProvider(timeout_s=sub_t),
            "bing_news": BingNewsRSSProvider(timeout_s=sub_t),
            "google_news": GoogleNewsRSSProvider(lang="en", timeout_s=sub_t),
            "ddg_lite": DuckDuckGoLiteProvider(timeout_s=sub_t),
            "wikipedia": WikipediaAPIProvider(lang="en", timeout_s=sub_t),
            "baike_baidu": BaiduBaikeAPIProvider(timeout_s=sub_t),
            "arxiv": ArxivAPIProvider(timeout_s=sub_t),
            "hn_algolia": HackerNewsAlgoliaProvider(timeout_s=sub_t),
            "github": GitHubRepoAPIProvider(timeout_s=sub_t),
            "huggingface": HuggingFaceHubAPIProvider(timeout_s=sub_t),
        }

    def set_region_mode(self, mode: str) -> None:
        if mode in ("global", "china_direct"):
            self.region_mode = mode

    @staticmethod
    def fuse_rrf(
        ranked_lists: Sequence[Tuple[str, List[SearchSnippet]]],
        max_results: int = 5,
        k: float = 60.0,
    ) -> List[SearchSnippet]:
        """Reciprocal Rank Fusion with redirect unwrapping, URL & title-Jaccard dedup, and corroboration boost."""
        scores: Dict[str, float] = {}
        best_snip: Dict[str, SearchSnippet] = {}
        source_sets: Dict[str, set] = {}
        title_toks_by_key: Dict[str, set] = {}

        for src_name, snips in ranked_lists:
            for rank, s in enumerate(snips, 1):
                unwrapped_url = _unwrap_redirect_url(s.url)
                if unwrapped_url != s.url:
                    s = SearchSnippet(
                        title=s.title,
                        url=unwrapped_url,
                        content=s.content,
                        trust_score=s.trust_score,
                        poison_detected=s.poison_detected,
                        poison_reasons=list(s.poison_reasons),
                    )
                key = _canonicalize_url(s.url) or f"title:{(s.title or '').strip().lower()[:80]}"
                if not key:
                    continue
                t_toks = _title_tokens(s.title)
                # Merge opaque Google News / duplicate syndicated stories sharing >= 0.72 title overlap
                if key not in best_snip and len(t_toks) >= 3:
                    for existing_key, ex_toks in title_toks_by_key.items():
                        if len(ex_toks) >= 3:
                            inter = len(t_toks & ex_toks)
                            union = len(t_toks | ex_toks)
                            if union > 0 and (inter / float(union)) >= 0.72:
                                key = existing_key
                                break

                scores[key] = scores.get(key, 0.0) + (1.0 / (k + float(rank)))
                source_sets.setdefault(key, set()).add(src_name)
                if key not in title_toks_by_key:
                    title_toks_by_key[key] = t_toks
                prev = best_snip.get(key)
                if prev is None:
                    best_snip[key] = s
                else:
                    # Prefer direct publisher URL over opaque news.google.com redirect, or richer snippet
                    prev_opaque = "news.google.com/rss/articles/" in (prev.url or "")
                    cur_opaque = "news.google.com/rss/articles/" in (s.url or "")
                    if (prev_opaque and not cur_opaque) or (
                        prev_opaque == cur_opaque and len(s.content or "") > len(prev.content or "")
                    ):
                        best_snip[key] = s

        # Boost stories corroborated by >=2 independent sources
        for key, srcs in source_sets.items():
            if len(srcs) >= 2:
                scores[key] += 0.015 * float(len(srcs) - 1)

        ordered = sorted(best_snip.keys(), key=lambda u: scores.get(u, 0.0), reverse=True)
        return [best_snip[u] for u in ordered[:max_results]]

    async def search(self, query: str, max_results: int = 5) -> List[SearchSnippet]:
        wiki_lang, selected = classify_omni_query(query, region_mode=self.region_mode)
        now = time.monotonic()
        active_names = [
            n
            for n in selected
            if n in self.providers and self._provider_cooldown_until.get(n, 0.0) <= now
        ]
        if not active_names:
            # All preferred sources cooling down or custom mock dict -> fall back to any available providers
            active_names = [n for n in selected if n in self.providers] or list(self.providers.keys())[:3]
        per_src_cap = max(2, min(4, max_results))
        sub_timeout = max(0.05, min(3.4, self.timeout_s * 0.85))

        ascii_q = _extract_ascii_entity_query(query)

        async def _call_one(name: str) -> Tuple[str, List[SearchSnippet]]:
            prov = self.providers[name]
            sub_q = ascii_q if (name in ("huggingface", "github", "arxiv", "hn_algolia") and ascii_q) else query
            if name == "wikipedia" and isinstance(prov, WikipediaAPIProvider):
                coro = prov.search(query, max_results=per_src_cap, lang=wiki_lang)
            elif name == "google_news" and isinstance(prov, GoogleNewsRSSProvider):
                coro = prov.search(query, max_results=per_src_cap, lang=wiki_lang)
            else:
                coro = prov.search(sub_q, max_results=per_src_cap)
            res = await asyncio.wait_for(coro, timeout=sub_timeout)
            return name, list(res or [])

        raw_outcomes = await asyncio.gather(
            *(_call_one(n) for n in active_names), return_exceptions=True
        )
        ok_lists: List[Tuple[str, List[SearchSnippet]]] = []
        errors: List[str] = []
        for name, outcome in zip(active_names, raw_outcomes):
            if isinstance(outcome, BaseException):
                errors.append(f"{name}:{type(outcome).__name__}")
                cnt = self._provider_failures.get(name, 0) + 1
                self._provider_failures[name] = cnt
                if cnt >= 2:
                    self._provider_cooldown_until[name] = time.monotonic() + self.provider_cooldown_s
            else:
                self._provider_failures[name] = 0
                self._provider_cooldown_until.pop(name, None)
                ok_lists.append(outcome)

        if not ok_lists:
            raise RuntimeError(f"All omni zero-key providers failed ({', '.join(errors)})")
        return self.fuse_rrf(ok_lists, max_results=max_results)


# ----------------------------------------------------------------------
# Crash-Proof Web Gateway (Bulkhead + Circuit Breaker + Multi-Tier Fallback)
# ----------------------------------------------------------------------
@dataclass
class WebEvidenceResult:
    status: str  # live_web | cached_web | degraded_disk_cache | degraded_local_kb | degraded_offline
    sanitized_query: str
    redacted_count: int
    snippets: List[Dict[str, Any]]
    evidence_xml: str
    trust_score: float
    cached: bool
    circuit_state: str
    poison_blocked: List[str] = field(default_factory=list)
    contradictions: List[str] = field(default_factory=list)
    error: Optional[str] = None
    latency_ms: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class CrashProofWebGateway:
    """Bulkhead-isolated, circuit-broken, crash-proof web search gateway with multi-tier fallback."""

    STATE_CLOSED = "CLOSED"
    STATE_OPEN = "OPEN"
    STATE_HALF_OPEN = "HALF_OPEN"

    def __init__(
        self,
        config: ModelBankConfig,
        store: DiskEvolveStore,
        provider: Optional[BaseSearchProvider] = None,
        redactor: Optional[PIISecretRedactor] = None,
        sanitizer: Optional[AntiPoisonSanitizer] = None,
    ) -> None:
        self.config = config
        self.store = store
        if provider is not None:
            self.provider: BaseSearchProvider = provider
        elif config.searxng_url:
            self.provider = SearXNGProvider(
                config.searxng_url,
                timeout_s=config.web_timeout_s,
                allow_private=config.allow_private_backends,
            )
        else:
            self.provider = OmniZeroKeySearchProvider(timeout_s=config.web_timeout_s)
        self.redactor = redactor or PIISecretRedactor()
        self.neural_classifier = WebGuardNeuralClassifier()
        if sanitizer is not None:
            self.sanitizer = sanitizer
        else:
            guard_fn = self.neural_classifier.predict if self.neural_classifier.available else None
            self.sanitizer = AntiPoisonSanitizer(neural_guard=guard_fn)
        self.region_mode: str = "global"

        self._semaphore: Optional[asyncio.Semaphore] = None
        self._web_inflight: Dict[str, asyncio.Future] = {}
        self._state: str = self.STATE_CLOSED
        self._failure_count: int = 0
        self._opened_at: float = 0.0
        self._half_open_probe_inflight: bool = False
        self._last_error: Optional[str] = None

        self.total_requests: int = 0
        self.live_successes: int = 0
        self.web_cache_hits: int = 0
        self.web_single_flight_coalesced: int = 0
        self.degraded_fallbacks: int = 0
        self.poison_blocked_count: int = 0

    def _get_semaphore(self) -> asyncio.Semaphore:
        if self._semaphore is None:
            self._semaphore = asyncio.Semaphore(self.config.max_concurrent_web)
        return self._semaphore

    @property
    def circuit_state(self) -> str:
        if (
            self._state == self.STATE_OPEN
            and (time.monotonic() - self._opened_at) >= self.config.cb_recovery_timeout_s
        ):
            return self.STATE_HALF_OPEN
        return self._state

    def _transition_state(self, new_state: str, reason: str) -> None:
        old = self._state
        if old == new_state:
            return
        self._state = new_state
        if new_state == self.STATE_OPEN:
            self._opened_at = time.monotonic()
        self.store.log_audit(
            "circuit_transition",
            {
                "from": old,
                "to": new_state,
                "reason": reason,
                "failure_count": self._failure_count,
            },
        )

    def _record_failure(self, err_msg: str) -> None:
        self._last_error = err_msg
        self._failure_count += 1
        if (
            self._state == self.STATE_HALF_OPEN
            or self._failure_count >= self.config.cb_failure_threshold
        ):
            self._transition_state(self.STATE_OPEN, err_msg)

    def _record_success(self) -> None:
        self._failure_count = 0
        self._last_error = None
        if self._state != self.STATE_CLOSED:
            self._transition_state(self.STATE_CLOSED, "probe_succeeded")

    @staticmethod
    async def _tcp_probe(host: str, port: int, timeout_s: float) -> bool:
        try:
            _, writer = await asyncio.wait_for(
                asyncio.open_connection(host, port),
                timeout=timeout_s,
            )
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass
            return True
        except Exception:
            return False

    async def probe_startup_connectivity(
        self,
        probe_host: Optional[str] = None,
        probe_port: Optional[int] = None,
    ) -> bool:
        """Non-blocking dual-region (Global + Mainland China direct) network detector. Never raises."""
        if (
            self.config.notification_mode == "offline_only"
            or not self.config.auto_detect_network
        ):
            return False
        timeout_s = max(0.2, float(self.config.network_probe_timeout_s))

        # Explicit target or custom SearXNG host
        if probe_host is not None or self.config.searxng_url:
            if probe_host is None:
                parsed = urllib.parse.urlparse(self.config.searxng_url)
                probe_host = parsed.hostname or "127.0.0.1"
                probe_port = parsed.port or (443 if parsed.scheme == "https" else 80)
            ok = await self._tcp_probe(probe_host, int(probe_port or 443), timeout_s)
            if ok:
                self._record_success()
                return True
            self._transition_state(
                self.STATE_OPEN, "startup_intranet_no_internet:ProbeFailed"
            )
            return False

        # Dual-region parallel probe: works seamlessly in BOTH Mainland China (no VPN!) & Global networks
        g_ok, cn_ok = await asyncio.gather(
            self._tcp_probe("huggingface.co", 443, timeout_s),
            self._tcp_probe("cn.bing.com", 443, timeout_s),
        )
        if g_ok:
            self.region_mode = "global"
            if isinstance(self.provider, OmniZeroKeySearchProvider):
                self.provider.set_region_mode("global")
            self._record_success()
            return True
        if cn_ok:
            self.region_mode = "china_direct"
            if isinstance(self.provider, OmniZeroKeySearchProvider):
                self.provider.set_region_mode("china_direct")
            self._record_success()
            return True

        self.region_mode = "offline"
        self._transition_state(
            self.STATE_OPEN, "startup_intranet_no_internet:DualRegionOffline"
        )
        return False

    def _fallback_from_disk(
        self,
        sanitized_query: str,
        redacted_count: int,
        reason: str,
        t0: float,
    ) -> WebEvidenceResult:
        """L2 Disk Web Cache (exact stale -> fuzzy) -> L3 Experience Bank -> degraded_offline."""
        self.degraded_fallbacks += 1
        cb = self.circuit_state

        exact_stale = self.store.get_web_evidence_exact(
            sanitized_query, allow_stale=True
        )
        if exact_stale is not None:
            ev = exact_stale["evidence"]
            snippets_raw = ev.get("snippets") or []
            trust = float(exact_stale["trust_score"])
            snips = [
                SearchSnippet(
                    title=str(s.get("title") or ""),
                    url=str(s.get("url") or ""),
                    content=str(s.get("content") or ""),
                    trust_score=float(s.get("trust_score", trust)),
                )
                for s in snippets_raw
            ]
            xml_block = self.sanitizer.format_evidence_block(
                snips, trust_score=trust, cached=True
            )
            self.web_cache_hits += 1
            return WebEvidenceResult(
                status="degraded_disk_cache",
                sanitized_query=sanitized_query,
                redacted_count=redacted_count,
                snippets=snippets_raw,
                evidence_xml=xml_block,
                trust_score=trust,
                cached=True,
                circuit_state=cb,
                error=reason,
                latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            )

        fuzzy_hits = self.store.search_web_evidence_fuzzy(
            sanitized_query, top_k=2, allow_stale=True
        )
        if fuzzy_hits:
            best = fuzzy_hits[0]
            ev = best["evidence"]
            snippets_raw = ev.get("snippets") or []
            trust = float(best["trust_score"])
            snips = [
                SearchSnippet(
                    title=str(s.get("title") or ""),
                    url=str(s.get("url") or ""),
                    content=str(s.get("content") or ""),
                    trust_score=float(s.get("trust_score", trust)),
                )
                for s in snippets_raw
            ]
            xml_block = self.sanitizer.format_evidence_block(
                snips, trust_score=trust, cached=True
            )
            self.web_cache_hits += 1
            return WebEvidenceResult(
                status="degraded_disk_cache",
                sanitized_query=sanitized_query,
                redacted_count=redacted_count,
                snippets=snippets_raw,
                evidence_xml=xml_block,
                trust_score=trust,
                cached=True,
                circuit_state=cb,
                error=reason,
                latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            )

        local_exps = self.store.search_experiences(
            sanitized_query, top_k=max(1, self.config.kb_top_k)
        )
        if local_exps:
            avg_conf = sum(float(e["confidence"]) for e in local_exps) / float(
                len(local_exps)
            )
            lines = [
                f"[{idx}] (source={e['source']}, conf={float(e['confidence']):.2f}) "
                f"{e['title']}: {e['content']}"
                for idx, e in enumerate(local_exps, 1)
            ]
            kb_xml = (
                f'<verified_experience_memory count="{len(local_exps)}" '
                f'kb_version="{self.store.get_kb_version()}">\n'
                + "\n".join(lines)
                + "\n</verified_experience_memory>"
            )
            return WebEvidenceResult(
                status="degraded_local_kb",
                sanitized_query=sanitized_query,
                redacted_count=redacted_count,
                snippets=[
                    {
                        "title": e["title"],
                        "url": f"local://experience_bank/{e['id']}",
                        "content": e["content"],
                        "trust_score": float(e["confidence"]),
                    }
                    for e in local_exps
                ],
                evidence_xml=kb_xml,
                trust_score=round(avg_conf, 4),
                cached=True,
                circuit_state=cb,
                error=reason,
                latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            )

        return WebEvidenceResult(
            status="degraded_offline",
            sanitized_query=sanitized_query,
            redacted_count=redacted_count,
            snippets=[],
            evidence_xml="",
            trust_score=0.0,
            cached=False,
            circuit_state=cb,
            error=reason,
            latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
        )

    async def search(
        self,
        raw_query: str,
        max_results: int = 5,
        force_offline: bool = False,
    ) -> WebEvidenceResult:
        """Execute redacted, cached, anti-poisoned, circuit-broken search. NEVER raises."""
        t0 = time.perf_counter()
        self.total_requests += 1

        sanitized_query, redacted_count, categories = self.redactor.redact_detailed(
            raw_query
        )
        if redacted_count > 0:
            self.store.log_audit(
                "pii_redacted",
                {
                    "redacted_count": redacted_count,
                    "categories": categories,
                    "sanitized_preview": sanitized_query[:160],
                },
            )

        fresh_cached = self.store.get_web_evidence_exact(
            sanitized_query, allow_stale=False
        )
        if fresh_cached is not None:
            self.web_cache_hits += 1
            ev = fresh_cached["evidence"]
            snippets_raw = ev.get("snippets") or []
            trust = float(fresh_cached["trust_score"])
            snips = [
                SearchSnippet(
                    title=str(s.get("title") or ""),
                    url=str(s.get("url") or ""),
                    content=str(s.get("content") or ""),
                    trust_score=float(s.get("trust_score", trust)),
                )
                for s in snippets_raw
            ]
            xml_block = self.sanitizer.format_evidence_block(
                snips,
                trust_score=trust,
                cached=True,
                contradictions=ev.get("contradictions") or [],
            )
            self.store.log_audit(
                "cache_hit",
                {"tier": "web_evidence_exact", "query": sanitized_query[:120]},
            )
            return WebEvidenceResult(
                status="cached_web",
                sanitized_query=sanitized_query,
                redacted_count=redacted_count,
                snippets=snippets_raw,
                evidence_xml=xml_block,
                trust_score=trust,
                cached=True,
                circuit_state=self.circuit_state,
                contradictions=ev.get("contradictions") or [],
                latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            )

        if force_offline or self.config.notification_mode == "offline_only":
            return self._fallback_from_disk(
                sanitized_query, redacted_count, "offline_only_mode", t0
            )

        if self._state == self.STATE_OPEN:
            elapsed = time.monotonic() - self._opened_at
            if elapsed >= self.config.cb_recovery_timeout_s:
                self._transition_state(self.STATE_HALF_OPEN, "recovery_timeout_elapsed")
            else:
                return self._fallback_from_disk(
                    sanitized_query,
                    redacted_count,
                    f"circuit_open:{self._last_error or 'upstream_unhealthy'}",
                    t0,
                )

        # Single-probe HALF_OPEN gate: prevent thundering herd during recovery probe
        is_half_open_probe = False
        if self._state == self.STATE_HALF_OPEN:
            if self._half_open_probe_inflight:
                return self._fallback_from_disk(
                    sanitized_query,
                    redacted_count,
                    "circuit_half_open_probing",
                    t0,
                )
            self._half_open_probe_inflight = True
            is_half_open_probe = True

        sf_key = " ".join(sanitized_query.lower().split())
        if self.config.enable_single_flight and sf_key in self._web_inflight:
            if is_half_open_probe:
                self._half_open_probe_inflight = False
            self.web_single_flight_coalesced += 1
            shared_res: WebEvidenceResult = await asyncio.shield(self._web_inflight[sf_key])
            return WebEvidenceResult(
                status=shared_res.status,
                sanitized_query=sanitized_query,
                redacted_count=redacted_count,
                snippets=[dict(s) for s in shared_res.snippets],
                evidence_xml=shared_res.evidence_xml,
                trust_score=shared_res.trust_score,
                cached=True,
                circuit_state=shared_res.circuit_state,
                poison_blocked=list(shared_res.poison_blocked),
                contradictions=list(shared_res.contradictions),
                error=shared_res.error,
                latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            )

        loop = asyncio.get_running_loop()
        sf_fut: Optional[asyncio.Future] = None
        if self.config.enable_single_flight:
            sf_fut = loop.create_future()
            self._web_inflight[sf_key] = sf_fut

        try:
            res = await self._live_fetch_and_persist(
                sanitized_query=sanitized_query,
                redacted_count=redacted_count,
                max_results=max_results,
                t0=t0,
            )
            if sf_fut is not None and not sf_fut.done():
                sf_fut.set_result(res)
            return res
        except BaseException as exc:
            if sf_fut is not None and not sf_fut.done():
                sf_fut.set_exception(exc)
                if not sf_fut.cancelled():
                    sf_fut.exception()
            raise
        finally:
            if is_half_open_probe:
                self._half_open_probe_inflight = False
            if sf_fut is not None:
                self._web_inflight.pop(sf_key, None)

    async def _live_fetch_and_persist(
        self,
        sanitized_query: str,
        redacted_count: int,
        max_results: int,
        t0: float,
    ) -> WebEvidenceResult:
        try:
            sem = self._get_semaphore()
            async with sem:
                raw_snippets = await asyncio.wait_for(
                    self.provider.search(sanitized_query, max_results=max_results),
                    timeout=self.config.web_timeout_s,
                )
        except asyncio.CancelledError:
            raise
        except asyncio.TimeoutError:
            self._record_failure(f"timeout>{self.config.web_timeout_s}s")
            return self._fallback_from_disk(
                sanitized_query,
                redacted_count,
                f"web_timeout_{self.config.web_timeout_s}s",
                t0,
            )
        except Exception as exc:
            err_msg = f"{type(exc).__name__}:{exc}"
            self._record_failure(err_msg)
            return self._fallback_from_disk(
                sanitized_query, redacted_count, err_msg, t0
            )

        self._record_success()
        self.live_successes += 1

        verified, contradictions, poison_events = self.sanitizer.cross_verify_snippets(
            raw_snippets
        )
        if poison_events:
            self.poison_blocked_count += len(poison_events)
            self.store.log_audit(
                "poison_blocked",
                {
                    "query": sanitized_query[:120],
                    "events": poison_events,
                },
            )

        if verified:
            avg_trust = round(
                sum(s.trust_score for s in verified) / float(len(verified)), 4
            )
        else:
            avg_trust = 0.0

        xml_block = (
            self.sanitizer.format_evidence_block(
                verified,
                trust_score=avg_trust,
                cached=False,
                contradictions=contradictions,
            )
            if verified
            else ""
        )
        snippets_dicts = [s.to_dict() for s in verified]

        if verified:
            self.store.put_web_evidence(
                sanitized_query,
                {
                    "snippets": snippets_dicts,
                    "contradictions": contradictions,
                },
                trust_score=avg_trust,
                ttl_s=self.config.web_cache_ttl_s,
            )

        self.store.log_audit(
            "web_query",
            {
                "sanitized_query": sanitized_query[:160],
                "redacted_count": redacted_count,
                "verified_sources": len(verified),
                "poison_events": len(poison_events),
                "trust_score": avg_trust,
            },
        )

        return WebEvidenceResult(
            status="live_web",
            sanitized_query=sanitized_query,
            redacted_count=redacted_count,
            snippets=snippets_dicts,
            evidence_xml=xml_block,
            trust_score=avg_trust,
            cached=False,
            circuit_state=self.circuit_state,
            poison_blocked=poison_events,
            contradictions=contradictions,
            latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
        )

    def get_metrics(self) -> Dict[str, Any]:
        return {
            "circuit_state": self.circuit_state,
            "region_mode": self.region_mode,
            "neural_guard_active": bool(self.sanitizer.neural_guard is not None),
            "failure_count": self._failure_count,
            "last_error": self._last_error,
            "total_requests": self.total_requests,
            "live_successes": self.live_successes,
            "web_cache_hits": self.web_cache_hits,
            "web_single_flight_coalesced": self.web_single_flight_coalesced,
            "degraded_fallbacks": self.degraded_fallbacks,
            "poison_blocked_count": self.poison_blocked_count,
        }
