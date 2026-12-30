"""3-Layer Anti-Poisoning, PII Redaction, and Crash-Proof Web Gateway for ModelBank."""

from __future__ import annotations

import asyncio
import html
import ipaddress
import json
import re
import time
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .config import ModelBankConfig, make_safe_urllib_opener, validate_outbound_url
from .storage import DiskEvolveStore, tokenize_multilingual

_MAX_WEB_RESP_BYTES = 4 * 1024 * 1024
_EVIDENCE_DELIMITER_RE = re.compile(
    r"</?(?:untrusted_web_evidence|verified_experience_memory)[^>]*>",
    re.IGNORECASE,
)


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

    def _is_severe_poison(self, reasons: Sequence[str]) -> bool:
        severe_tags = {tag for tag, _, sev in self._POISON_PATTERNS if sev}
        return any(r in severe_tags for r in reasons)

    def cross_verify_snippets(
        self, snippets: Sequence[SearchSnippet]
    ) -> Tuple[List[SearchSnippet], List[str], List[str]]:
        """Sanitize, score, discard poisoned low-trust snippets, and detect contradictions."""
        cleaned_list: List[SearchSnippet] = []
        dropped_reasons: List[str] = []

        for snip in snippets:
            raw_url = (snip.url or "").strip()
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
            trust = self.domain_trust_score(snip.url)

            if poisoned:
                severe = self._is_severe_poison(reasons)
                if severe:
                    trust = round(trust * 0.22, 4)
                    if trust < 0.35 or len(c_body.replace("[NEUTRALIZED]", "").strip()) < 12:
                        dropped_reasons.append(
                            f"dropped:{snip.url or 'unknown'}:{','.join(reasons)}"
                        )
                        continue
                else:
                    trust = round(trust * 0.65, 4)
                    dropped_reasons.append(
                        f"sanitized:{snip.url or 'unknown'}:{','.join(reasons)}"
                    )

            cleaned_list.append(
                SearchSnippet(
                    title=c_title,
                    url=snip.url,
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
            headers={"User-Agent": "ModelBank/1.0.3", "Accept": "application/json"},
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
                "User-Agent": "Mozilla/5.0 (compatible; ModelBank/1.0.3)",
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
            self.provider = DuckDuckGoLiteProvider(timeout_s=config.web_timeout_s)
        self.redactor = redactor or PIISecretRedactor()
        self.sanitizer = sanitizer or AntiPoisonSanitizer()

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

    async def probe_startup_connectivity(
        self,
        probe_host: Optional[str] = None,
        probe_port: Optional[int] = None,
    ) -> bool:
        """Non-blocking zero-config intranet detector. Never raises."""
        if (
            self.config.notification_mode == "offline_only"
            or not self.config.auto_detect_network
        ):
            return False
        if probe_host is None:
            if self.config.searxng_url:
                parsed = urllib.parse.urlparse(self.config.searxng_url)
                probe_host = parsed.hostname or "127.0.0.1"
                probe_port = parsed.port or (443 if parsed.scheme == "https" else 80)
            else:
                probe_host = "1.1.1.1"
                probe_port = 443
        port = int(probe_port or 443)
        try:
            _, writer = await asyncio.wait_for(
                asyncio.open_connection(probe_host, port),
                timeout=float(self.config.network_probe_timeout_s),
            )
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass
            self._record_success()
            return True
        except Exception as exc:
            self._transition_state(
                self.STATE_OPEN, f"startup_intranet_no_internet:{type(exc).__name__}"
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
            "failure_count": self._failure_count,
            "last_error": self._last_error,
            "total_requests": self.total_requests,
            "live_successes": self.live_successes,
            "web_cache_hits": self.web_cache_hits,
            "web_single_flight_coalesced": self.web_single_flight_coalesced,
            "degraded_fallbacks": self.degraded_fallbacks,
            "poison_blocked_count": self.poison_blocked_count,
        }
