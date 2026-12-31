"""ModelBank Engine & ModelBank Studio: Zero-Dependency, Crash-Proof, 4-Tier Self-Evolving Serving Engine by ModelBank AI."""

from __future__ import annotations

from .backend_pool import BackendNode, HotPlugBackendPool
from .collaborator import (
    VALID_TASK_PROFILES,
    CollaborationReport,
    MultiExpertCollaborator,
    VerifierCheck,
    classify_task_profile,
    run_deterministic_validators,
)
from .config import (
    VALID_BACKEND_TYPES,
    VALID_COLLABORATION_MODES,
    VALID_NOTIFICATION_MODES,
    EvolveConfig,
    ModelBankConfig,
)
from .evolve_loop import (
    AdaptiveBanditRouter,
    BanditArm,
    EvolutionResult,
    ExperienceDistiller,
    OfflineLoRAEvolver,
    SpeculativePrefetcher,
    VisualCritiqueHelper,
)
from .hardware import (
    GPUDevice,
    HardwarePlan,
    HardwareProfile,
    TierOption,
    build_hardware_plan,
    detect_hardware,
)
from .mbpack import (
    MBPACK_SPEC_VERSION,
    TTL_PROFILES,
    VALID_DOMAINS,
    VALID_TTL_CLASSES,
    MBPackBuilder,
    MBPackHit,
    MBPackManifest,
    MBPackQueryResult,
    MBPackRecord,
    MBPackRegistry,
    PackBloomFilter,
    PackExpertONNXBridge,
    VectorsBQ1Reader,
    VectorsBQ1Writer,
    VectorsSQ8Reader,
    VectorsSQ8Writer,
    audit_mbpack,
    build_mbpack_from_folder,
    compact_mbpack,
    decode_chunk_blob,
    encode_chunk_blob,
)
from .mbpack_distill import (
    DistillStats,
    distill_corpus_to_mbpack,
    distill_jsonl_to_mbpack,
)
from .omni_experts import (
    ExpertInvocationResult,
    ExpertSpec,
    OmniExpertCoordinator,
    OmniExpertRouter,
)
from .ram_cache import RamDiskHotCache, probe_ramdisk_availability
from .runtime_manager import ManagedRuntimeManager
from .skills import (
    SkillCartridge,
    SkillCartridgeHub,
    SkillRouteDecision,
    inject_skill_system_prompt,
)
from .storage import DiskEvolveStore
from .tool_guard import (
    GUI_ACTION_NAMES,
    normalize_and_guard_tool_calls,
    parse_xml_tool_calls,
)
from .web_guard import (
    AntiPoisonSanitizer,
    ArxivAPIProvider,
    BaiduBaikeAPIProvider,
    BaseSearchProvider,
    BingNewsRSSProvider,
    BingRSSProvider,
    CNBingRSSProvider,
    CrashProofWebGateway,
    DEFAULT_WEB_SOURCE_MANIFEST,
    DuckDuckGoLiteProvider,
    GenericSpecSearchProvider,
    GitHubRepoAPIProvider,
    GoogleNewsRSSProvider,
    HackerNewsAlgoliaProvider,
    HuggingFaceHubAPIProvider,
    OmniZeroKeySearchProvider,
    PIISecretRedactor,
    SearchSnippet,
    SearXNGProvider,
    SourceHealthState,
    WebEvidenceResult,
    WebGuardNeuralClassifier,
    WebSourceSpec,
    WikipediaAPIProvider,
    classify_omni_query,
    load_web_source_specs,
)

__version__ = "2.0.0"

__all__ = [
    "__version__",
    "VALID_NOTIFICATION_MODES",
    "VALID_BACKEND_TYPES",
    "VALID_COLLABORATION_MODES",
    "VALID_TASK_PROFILES",
    "ModelBankConfig",
    "EvolveConfig",
    "VerifierCheck",
    "CollaborationReport",
    "MultiExpertCollaborator",
    "classify_task_profile",
    "run_deterministic_validators",
    "BackendNode",
    "HotPlugBackendPool",
    "RamDiskHotCache",
    "probe_ramdisk_availability",
    "GPUDevice",
    "HardwareProfile",
    "TierOption",
    "HardwarePlan",
    "detect_hardware",
    "build_hardware_plan",
    "ManagedRuntimeManager",
    "SkillCartridge",
    "SkillRouteDecision",
    "SkillCartridgeHub",
    "inject_skill_system_prompt",
    "DiskEvolveStore",
    "PIISecretRedactor",
    "AntiPoisonSanitizer",
    "SearchSnippet",
    "WebEvidenceResult",
    "BaseSearchProvider",
    "SearXNGProvider",
    "DuckDuckGoLiteProvider",
    "BingRSSProvider",
    "CNBingRSSProvider",
    "BingNewsRSSProvider",
    "GoogleNewsRSSProvider",
    "WikipediaAPIProvider",
    "BaiduBaikeAPIProvider",
    "ArxivAPIProvider",
    "HackerNewsAlgoliaProvider",
    "GitHubRepoAPIProvider",
    "HuggingFaceHubAPIProvider",
    "DEFAULT_WEB_SOURCE_MANIFEST",
    "WebSourceSpec",
    "SourceHealthState",
    "GenericSpecSearchProvider",
    "load_web_source_specs",
    "OmniZeroKeySearchProvider",
    "WebGuardNeuralClassifier",
    "classify_omni_query",
    "CrashProofWebGateway",
    "BanditArm",
    "AdaptiveBanditRouter",
    "ExperienceDistiller",
    "EvolutionResult",
    "OfflineLoRAEvolver",
    "SpeculativePrefetcher",
    "VisualCritiqueHelper",
    "MBPACK_SPEC_VERSION",
    "TTL_PROFILES",
    "VALID_TTL_CLASSES",
    "VALID_DOMAINS",
    "MBPackRecord",
    "MBPackManifest",
    "MBPackHit",
    "MBPackQueryResult",
    "MBPackBuilder",
    "MBPackRegistry",
    "PackBloomFilter",
    "PackExpertONNXBridge",
    "VectorsBQ1Writer",
    "VectorsBQ1Reader",
    "VectorsSQ8Writer",
    "VectorsSQ8Reader",
    "encode_chunk_blob",
    "decode_chunk_blob",
    "build_mbpack_from_folder",
    "audit_mbpack",
    "compact_mbpack",
    "DistillStats",
    "distill_corpus_to_mbpack",
    "distill_jsonl_to_mbpack",
    "ExpertSpec",
    "ExpertInvocationResult",
    "OmniExpertCoordinator",
    "OmniExpertRouter",
    "GUI_ACTION_NAMES",
    "parse_xml_tool_calls",
    "normalize_and_guard_tool_calls",
    "ModelBankServer",
    "run_server",
    "launch_desktop",
]


def __getattr__(name: str):
    if name in ("ModelBankServer", "run_server"):
        from . import server as _server

        return getattr(_server, name)
    if name == "launch_desktop":
        from . import desktop as _desktop

        return getattr(_desktop, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
