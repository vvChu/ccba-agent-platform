"""test_skill_taxonomy_and_gates.py - Governance Tests for Skills Hierarchy & CI Gates (ADR-0040).

Verifies:
1. Real workspace satisfies all 4 Hard CI Gates (0 violations).
2. Zero-Duplicate Gate catches duplicate skill names across directories.
3. Context Budget Ceiling Gate catches bundles exceeding 10 model-invoked skills.
4. Description length gate catches model-invoked descriptions > 180 characters.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from scripts.governance import DocumentAuditor, SkillAuditor

pytestmark = [pytest.mark.fast, pytest.mark.unit]
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


def test_real_codebase_skill_ci_gates() -> None:
    """Verify that all skills in the platform pass 100% of CI gates and workspace checks."""
    auditor = DocumentAuditor(PROJECT_ROOT)
    skills_dir = PROJECT_ROOT / ".agents" / "skills"
    assert skills_dir.exists()

    # 1. Check individual skills
    skill_files = list(skills_dir.rglob("SKILL.md"))
    assert len(skill_files) > 50, f"Expected >50 skills, found {len(skill_files)}"

    for sf in skill_files:
        issues = auditor.audit_skill(sf)
        assert len(issues) == 0, f"Skill {sf} has issues: {[i.message for i in issues]}"

    # 2. Check workspace-level hard gates
    gate_issues = auditor.audit_workspace_gates(skills_dir)
    assert len(gate_issues) == 0, (
        f"Workspace hard gate violations: {[g.message for g in gate_issues]}"
    )


def test_zero_duplicate_gate_catches_duplicates(tmp_path: Path) -> None:
    """Verify that SkillAuditor flags duplicate skill names across directories."""
    auditor = SkillAuditor(tmp_path)
    skill_a = tmp_path / "skill_a" / "SKILL.md"
    skill_b = tmp_path / "skill_b" / "SKILL.md"
    skill_a.parent.mkdir(parents=True)
    skill_b.parent.mkdir(parents=True)

    skill_a.write_text(
        "---\nname: my-duplicate-skill\ndescription: Test A\nbundle: _core\n---\n# Test A\n",
        encoding="utf-8",
    )
    skill_b.write_text(
        "---\nname: my-duplicate-skill\ndescription: Test B\nbundle: _qc\n---\n# Test B\n",
        encoding="utf-8",
    )

    issues = auditor.audit_workspace_gates(tmp_path)
    dup_issues = [i for i in issues if i.category == "ZERO_DUPLICATE_GATE_VIOLATION"]
    assert len(dup_issues) == 1
    assert "Duplicate skill name 'my-duplicate-skill'" in dup_issues[0].message


def test_context_budget_ceiling_catches_overflow(tmp_path: Path) -> None:
    """Verify that SkillAuditor flags bundles with > 10 model-invoked skills."""
    auditor = SkillAuditor(tmp_path)
    bundle_dir = tmp_path / "overflow_bundle"
    bundle_dir.mkdir(parents=True)

    for i in range(12):
        sf = bundle_dir / f"skill_{i}" / "SKILL.md"
        sf.parent.mkdir(parents=True)
        sf.write_text(
            f"---\nname: skill-{i}\ndescription: Test skill {i}\nbundle: _test_bundle\n---\n# Skill {i}\n",
            encoding="utf-8",
        )

    issues = auditor.audit_workspace_gates(tmp_path)
    overflow_issues = [i for i in issues if i.category == "CONTEXT_BUDGET_CEILING_EXCEEDED"]
    assert len(overflow_issues) == 1
    assert "Bundle '_test_bundle' has 12 model-invoked skills" in overflow_issues[0].message


def test_description_length_limit_on_model_invoked(tmp_path: Path) -> None:
    """Verify that model-invoked skills with descriptions > 180 chars are flagged."""
    auditor = SkillAuditor(tmp_path)
    sf = tmp_path / "SKILL.md"
    long_desc = "A" * 185
    sf.write_text(
        f"---\nname: long-desc-skill\ndescription: {long_desc}\nbundle: _core\n---\n# Long Desc\n",
        encoding="utf-8",
    )

    issues = auditor.audit_skill(sf)
    desc_issues = [i for i in issues if i.category == "DESCRIPTION_TOO_LONG"]
    assert len(desc_issues) == 1
    assert "exceeds 180 character limit" in desc_issues[0].message


def _load_skill_frontmatter(skill_name: str) -> tuple[dict[str, Any], str]:
    """Load YAML frontmatter and full content of a Hub skill."""
    import yaml

    sf = PROJECT_ROOT / ".agents" / "skills" / skill_name / "SKILL.md"
    text = sf.read_text(encoding="utf-8")
    parts = text.split("---", 2)
    fm = yaml.safe_load(parts[1]) or {}
    return fm, text


def test_collision_cluster_descriptions_and_exclusions() -> None:
    """Verify COND-01 & COND-02: <=180 char descriptions and one-way exclusions."""
    collision_skills = [
        "ccba-ai-qc",
        "ccba-ai-qc-pccc-audit",
        "ccba-ai-pdf-preprocessor",
        "ccba-markdown-document-processing",
        "ccba-legal-advisor",
        "ccba-legal-document-tracker",
        "ccba-legal-intel",
        "ccba-legal-ingest",
        "bigbim-vbpl-digest",
        "ccba-ai-gateway-sdk",
    ]
    for name in collision_skills:
        fm, _ = _load_skill_frontmatter(name)
        desc = str(fm.get("description", ""))
        assert 50 <= len(desc) <= 180, f"{name} description len={len(desc)} violates <=180 cap"
        assert "Không dùng" in desc, f"{name} description missing explicit exclusion clause"

    advisor_fm, _ = _load_skill_frontmatter("ccba-legal-advisor")
    advisor_triggers = [str(t).lower() for t in advisor_fm.get("triggers", [])]
    assert "pccc" not in advisor_triggers, "ccba-legal-advisor must not overlap 'pccc' trigger"

    intel_fm, _ = _load_skill_frontmatter("ccba-legal-intel")
    intel_triggers = [str(t).lower() for t in intel_fm.get("triggers", [])]
    assert "crawl law" not in intel_triggers, (
        "ccba-legal-intel must not overlap 'crawl law' trigger"
    )


_ROUTING_STOPWORDS = {
    "cho",
    "của",
    "các",
    "vào",
    "qua",
    "khi",
    "cần",
    "với",
    "bằng",
    "hoặc",
    "không",
    "dùng",
    "văn",
    "bản",
    "tài",
    "liệu",
    "hồ",
    "sơ",
    "quy",
    "định",
    "pháp",
    "luật",
    "lý",
    "xây",
    "dựng",
    "trình",
    "toàn",
    "mới",
    "từ",
    "để",
    "và",
}

COLLISION_CLUSTERS: dict[str, list[str]] = {
    "qc": ["ccba-ai-qc", "ccba-ai-qc-pccc-audit"],
    "pdf_md": ["ccba-ai-pdf-preprocessor", "ccba-markdown-document-processing"],
    "legal": [
        "ccba-legal-advisor",
        "ccba-legal-document-tracker",
        "ccba-legal-intel",
        "ccba-legal-ingest",
        "bigbim-vbpl-digest",
    ],
    "spark_ai": ["ccba-ai-gateway-sdk", "ccba-vllm-manager"],
}

STAY_OFF_ROUTING_MATRIX: list[tuple[str, str, list[str], list[str]]] = [
    (
        "ccba-ai-qc",
        "qc",
        [
            "Chạy discovery và ghép ảnh quad-view kiểm tra xung đột bản vẽ đa bộ môn qua qcauditpipeline",
            "Điều phối toàn trình bản vẽ đa bộ môn và xuất heat map",
            "Kiểm tra quad-view vision trên hồ sơ bản vẽ đa bộ môn",
        ],
        [
            "Thẩm tra thuyết minh PCCC và lối thoát nạn QCVN 06 bằng semantic map-reduce",
            "Kiểm tra thiết bị chữa cháy và báo cháy TCVN 3890 trong thuyết minh PCCC",
        ],
    ),
    (
        "ccba-ai-qc-pccc-audit",
        "qc",
        [
            "Thẩm tra PCCC chuyên sâu thuyết minh QCVN 06 và MEP thoát nạn qua semantic map-reduce",
            "Chạy pccc audit kiểm tra thiết bị chữa cháy và hệ thống báo cháy TCVN 3890",
            "Rà soát hồ sơ thiết kế PCCC và thiết bị chữa cháy bằng semantic map-reduce",
        ],
        [
            "Điều phối bản vẽ đa bộ môn toàn dự án bằng quad-view vision và heat map",
            "Chạy discovery toàn dự án qua qcauditpipeline cho bản vẽ đa bộ môn",
        ],
    ),
    (
        "ccba-ai-pdf-preprocessor",
        "pdf_md",
        [
            "Chạy preprocessor để phân đoạn segmenting, chunk pdf và tiling bản vẽ lớn cho AI Vision",
            "Tiền xử lý scan pdf phức tạp và cắt tiling bản vẽ lớn cho AI Vision",
            "Phân đoạn segment pdf và chunking bản vẽ lớn trước khi đưa vào AI Vision",
        ],
        [
            "Chuyển đổi tài liệu thông thường từ Word sang Markdown qua ConversionPipeline",
            "Chuẩn hóa markdown và xử lý markdown cho báo cáo thuyết minh Word",
        ],
    ),
    (
        "ccba-markdown-document-processing",
        "pdf_md",
        [
            "Chuyển đổi và chuẩn hóa markdown từ tài liệu thông thường Word qua ConversionPipeline",
            "Thực hiện document processing và xử lý markdown từ file Word thuyết minh",
            "Chuẩn hóa markdown và cấu trúc tài liệu thông thường qua ConversionPipeline",
        ],
        [
            "Phân đoạn segmenting và cắt mảnh tiling bản vẽ lớn cho AI Vision bằng preprocessor",
            "Tiền xử lý scan pdf bản vẽ lớn bằng chunk pdf và tiling bản vẽ cho AI Vision",
        ],
    ),
    (
        "ccba-legal-advisor",
        "legal",
        [
            "Tư vấn giải đáp tình huống và xuất Phiếu Ý kiến Pháp lý trích dẫn OKF v2.4 (tu van phap ly)",
            "Phỏng vấn làm rõ ngữ cảnh dự án để lập legal opinion và phiếu ý kiến pháp lý",
            "Giải đáp tình huống thẩm định dự án và xuất phiếu ý kiến pháp lý (giai dap phap luat)",
        ],
        [
            "Cào và nạp văn bản mới từ TVPL bằng thu thap van ban (ingest law)",
            "Quản lý vòng đời legal_registry.yaml và hợp nhất VBHN qua VBHNEngine",
        ],
    ),
    (
        "ccba-legal-document-tracker",
        "legal",
        [
            "Quản lý vòng đời legal_registry.yaml và hợp nhất văn bản VBHN qua VBHNEngine",
            "So sánh ast diff cũ-mới và cập nhật legal_registry cho văn bản hợp nhất vbhn",
            "Theo dõi vòng đời văn bản trong legal_registry.yaml bằng VBHNEngine",
        ],
        [
            "Phỏng vấn tình huống để lập Phiếu Ý kiến Pháp lý trích dẫn OKF v2.4 (legal opinion)",
            "Thu thập văn bản gốc từ TVPL và chuyển đổi chuẩn OKF v2.4 (ingest law)",
        ],
    ),
    (
        "ccba-legal-intel",
        "legal",
        [
            "Phân tích đồ thị quan hệ (legal graph), tra cứu điều khoản get-clause và sinh checklist tuân thủ",
            "Chạy query get-clause trên đồ thị pháp luật và xuất legal checklist tuân thủ",
            "Tra cứu điều khoản bảng biểu bằng get-clause và phân tích legal graph",
        ],
        [
            "Thu thập văn bản mới từ TVPL và kiểm định 15-Gate CI (thu thap van ban)",
            "Tư vấn tình huống và lập Phiếu Ý kiến Pháp lý (phieu y kien phap ly)",
        ],
    ),
    (
        "ccba-legal-ingest",
        "legal",
        [
            "Thu thập văn bản gốc từ TVPL, chuyển đổi OKF v2.4 và kiểm định 15-Gate CI (thu thap van ban)",
            "Chạy ingest law để nạp văn bản gốc từ TVPL và kiểm định 15-Gate CI",
            "Nạp văn bản mới từ TVPL (nap van ban) và đóng gói chuẩn OKF v2.4 qua 15-Gate CI",
        ],
        [
            "Tư vấn tình huống dự án và xuất Phiếu Ý kiến Pháp lý (tu van phap ly)",
            "Tra cứu điều khoản lẻ bằng get-clause và phân tích đồ thị quan hệ (legal graph)",
        ],
    ),
    (
        "bigbim-vbpl-digest",
        "legal",
        [
            "Tra cứu và tóm lược nghị định BIM (NĐ 206/207/217/2026) cùng tiêu chuẩn ISO 19650",
            "Tóm lược điều khoản BIM trong Luật 135/2025 và quy định nộp BIM theo ISO 19650-1/2/3/5",
            "Rà soát pháp lý BIM Việt Nam (Luật 135/2025, NĐ 206/2026) và tiêu chuẩn ISO 19650",
        ],
        [
            "Tư vấn giải đáp tình huống ngoài phạm vi BIM và lập Phiếu Ý kiến Pháp lý (legal opinion)",
            "Quản lý vòng đời legal_registry.yaml và hợp nhất VBHN ngoài BIM qua VBHNEngine",
        ],
    ),
    (
        "ccba-ai-gateway-sdk",
        "spark_ai",
        [
            "Kết nối AI Gateway trên Server Spark qua Python package ccba-ai",
            "Sử dụng choose_model và ai.chat trong Python package ccba-ai để gọi AI Gateway",
            "Tích hợp Python package ccba-ai kết nối AI Gateway đa mô hình trên Server Spark",
        ],
        [
            "Quản trị máy chủ vLLM và tối ưu hóa AOT Inductor cache trên DGX Blackwell GB10",
            "Cấu hình phân tách reasoning parser và Inductor cache cho máy chủ vLLM",
        ],
    ),
]


def _score_description(query: str, description: str) -> int:
    """Score a user query against a skill description's positive vs exclusion clauses."""
    import re

    parts = description.lower().split("không dùng", 1)
    pos_desc = parts[0]
    neg_desc = parts[1] if len(parts) > 1 else ""
    words = re.findall(
        r"[a-z0-9_àáảãạăắằẳẵặâấầẩẫậèéẻẽẹêếềểễệìíỉĩịòóỏõọôốồổỗộơớờởỡợùúủũụưứừửữựỳýỷỹỵđ-]+",
        query.lower(),
    )
    tokens = [w for w in words if len(w) >= 3 and w not in _ROUTING_STOPWORDS]
    score = 0
    for tok in tokens:
        if tok in pos_desc:
            score += 2
        if neg_desc and tok in neg_desc:
            score -= 3
    return score


def test_collision_cluster_stay_off_routing() -> None:
    """Verify COND-02 & COND-02R: 10 skills x (3 positive + 2 near-miss) = 50 cases on description & triggers."""
    fms = {s: _load_skill_frontmatter(s)[0] for c in COLLISION_CLUSTERS.values() for s in c}
    assert len(STAY_OFF_ROUTING_MATRIX) == 10
    total_cases = 0

    for skill_name, cluster_id, positives, near_misses in STAY_OFF_ROUTING_MATRIX:
        fm = fms[skill_name]
        desc = str(fm["description"])
        triggers = [str(t).lower() for t in fm.get("triggers", [])]
        siblings = [s for s in COLLISION_CLUSTERS[cluster_id] if s != skill_name]
        assert len(positives) == 3 and len(near_misses) == 2

        for pos in positives:
            total_cases += 1
            self_score = _score_description(pos, desc)
            sib_scores = {s: _score_description(pos, str(fms[s]["description"])) for s in siblings}
            assert self_score > 0 and all(self_score > sc for sc in sib_scores.values())
            assert any(t in pos.lower() for t in triggers)

        for nm in near_misses:
            total_cases += 1
            self_score = _score_description(nm, desc)
            sib_scores = {s: _score_description(nm, str(fms[s]["description"])) for s in siblings}
            assert self_score <= 0 and max(sib_scores.values()) > self_score
            assert all(t not in nm.lower() for t in triggers)

    assert total_cases == 50


def test_gateway_sdk_absorbs_hybrid_rag_routing_and_vllm_stay_off() -> None:
    """Verify ccba-ai-gateway-sdk absorbs Hybrid RAG (BM25/Embedding/RRF) probes while staying off ccba-vllm-manager."""
    gw_fm, _ = _load_skill_frontmatter("ccba-ai-gateway-sdk")
    vllm_fm, _ = _load_skill_frontmatter("ccba-vllm-manager")
    gw_desc, vllm_desc = str(gw_fm["description"]), str(vllm_fm["description"])
    gw_triggers = [str(t).lower() for t in gw_fm.get("triggers", [])]
    vllm_triggers = [str(t).lower() for t in vllm_fm.get("triggers", [])]

    rag_probes = [
        "Chạy tìm kiếm ngữ nghĩa kết hợp BM25 và Embedding với RRF Fusion (hybrid rag)",
        "Thực hiện embedding search kết hợp BM25 và RRF cho tài liệu kỹ thuật",
        "Xây dựng hybrid rag dùng BM25 và RRF Fusion để tìm kiếm ngữ nghĩa",
    ]
    for q in rag_probes:
        gw_sc = _score_description(q, gw_desc)
        vllm_sc = _score_description(q, vllm_desc)
        assert gw_sc > 0 and gw_sc > vllm_sc, (
            f"Hybrid RAG probe failed to route to gateway-sdk: {q!r} (gw={gw_sc}, vllm={vllm_sc})"
        )
        assert any(t in q.lower() for t in gw_triggers)
        assert all(t not in q.lower() for t in vllm_triggers)

    gw_probes = [
        "Kết nối AI Gateway Server Spark qua package ccba-ai và bật circuit breaker",
        "Cấu hình api circuit breaker với routing choose_model qua AI Gateway",
    ]
    for q in gw_probes:
        gw_sc = _score_description(q, gw_desc)
        vllm_sc = _score_description(q, vllm_desc)
        assert gw_sc > 0 and gw_sc > vllm_sc, (
            f"Gateway probe lost to vllm-manager: {q!r} (gw={gw_sc}, vllm={vllm_sc})"
        )
        assert any(t in q.lower() for t in gw_triggers)
        assert all(t not in q.lower() for t in vllm_triggers)


def test_wave2a_tier2a_demotion_aliases_and_spoke_cleanup(tmp_path: Path) -> None:
    """Verify Wave 2A demotion of 4 code-pattern skills, 1-hop aliases, bundle matrix, and --sync-item cleanup."""
    from scripts.spoke.sync.coordinator import SKILL_DEPRECATION_ALIASES
    from scripts.spoke.sync.scope_pruner import (
        cleanup_deprecated_single_item_aliases,
        reconcile_existing_skills,
    )

    demoted_map = {
        "ccba-append-only-logger": ("ccba-implement", ["append_only_logger_pattern.md"]),
        "ccba-file-stability-guard": ("ccba-implement", ["file_stability_guard_pattern.md"]),
        "ccba-api-circuit-breaker": ("ccba-ai-gateway-sdk", ["api_circuit_breaker.md"]),
        "ccba-llm-pipeline-patterns": (
            "ccba-ai-gateway-sdk",
            [
                "llm_pipeline_patterns.md",
                "core_pipeline_patterns_1_to_9.md",
                "advanced_pipeline_patterns_10_to_17.md",
            ],
        ),
    }
    alias_keys: set[str] = set()
    for old_skill, (master, ref_files) in demoted_map.items():
        assert not (PROJECT_ROOT / ".agents" / "skills" / old_skill).exists()
        master_dir = PROJECT_ROOT / ".agents" / "skills" / master
        master_text = (master_dir / "SKILL.md").read_text(encoding="utf-8")
        for rf in ref_files:
            assert (master_dir / "references" / rf).is_file()
            assert rf in master_text
        short_name = old_skill.removeprefix("ccba-")
        for k in (old_skill, short_name):
            assert SKILL_DEPRECATION_ALIASES.get(k) == master
            alias_keys.add(k)

    # Single-hop invariant: no target master for these 8 aliases is itself a deprecated alias key
    target_masters = {SKILL_DEPRECATION_ALIASES[k] for k in alias_keys}
    assert target_masters.isdisjoint(alias_keys)

    # Per-bundle reconcile matrix (COND-ALIAS-CUTOVER)
    sw_spoke = tmp_path / "software_spoke"
    sw_skills = sw_spoke / ".agents" / "skills"
    for k in alias_keys:
        (sw_skills / k).mkdir(parents=True, exist_ok=True)
    sw_actions = reconcile_existing_skills(
        sw_spoke,
        sw_skills,
        synced_skill_folders={"ccba-implement", "ccba-ai-gateway-sdk"},
        deprecation_aliases=SKILL_DEPRECATION_ALIASES,
        dry_run=False,
    )
    sw_status = {a["name"]: a["status"] for a in sw_actions}
    assert all(sw_status[k] == "DEPRECATED_REPLACED" for k in alias_keys)
    assert all(not (sw_skills / k).exists() for k in alias_keys)

    non_sw_spoke = tmp_path / "bim_spoke"
    non_sw_skills = non_sw_spoke / ".agents" / "skills"
    for k in alias_keys:
        (non_sw_skills / k).mkdir(parents=True, exist_ok=True)
    non_sw_actions = reconcile_existing_skills(
        non_sw_spoke,
        non_sw_skills,
        synced_skill_folders={"ccba-implement"},
        deprecation_aliases=SKILL_DEPRECATION_ALIASES,
        dry_run=False,
    )
    non_sw_status = {a["name"]: a["status"] for a in non_sw_actions}
    core_aliases = {
        "ccba-append-only-logger",
        "append-only-logger",
        "ccba-file-stability-guard",
        "file-stability-guard",
    }
    sw_aliases = alias_keys - core_aliases
    assert all(non_sw_status[k] == "DEPRECATED_REPLACED" for k in core_aliases)
    assert all(non_sw_status[k] == "PRESERVED" for k in sw_aliases)

    # --sync-item cleanup removes both short-name & ccba-* pair on non-Hub Spoke (COND-SYNC-ITEM-PAIR)
    sync_spoke = tmp_path / "single_item_spoke"
    si_skills = sync_spoke / ".agents" / "skills"
    for old_dir in ("ccba-api-circuit-breaker", "api-circuit-breaker"):
        (si_skills / old_dir).mkdir(parents=True, exist_ok=True)
    removed_dry = cleanup_deprecated_single_item_aliases(
        sync_spoke, PROJECT_ROOT, si_skills, "ccba-ai-gateway-sdk", SKILL_DEPRECATION_ALIASES, True
    )
    assert removed_dry == []
    assert (si_skills / "ccba-api-circuit-breaker").is_dir()
    assert (si_skills / "api-circuit-breaker").is_dir()
    removed_hub = cleanup_deprecated_single_item_aliases(
        sync_spoke, sync_spoke, si_skills, "ccba-ai-gateway-sdk", SKILL_DEPRECATION_ALIASES, False
    )
    assert removed_hub == []
    assert (si_skills / "ccba-api-circuit-breaker").is_dir()
    removed_live = cleanup_deprecated_single_item_aliases(
        sync_spoke, PROJECT_ROOT, si_skills, "ccba-ai-gateway-sdk", SKILL_DEPRECATION_ALIASES, False
    )
    assert removed_live == ["api-circuit-breaker", "ccba-api-circuit-breaker"]
    assert not (si_skills / "ccba-api-circuit-breaker").exists()
    assert not (si_skills / "api-circuit-breaker").exists()


def test_wave2b_hybrid_rag_demotion_and_flag_bundle_fixes(tmp_path: Path) -> None:
    """Verify Wave 2B Hybrid RAG demotion, --sync-item cleanup, and seminar/tvpl metadata fixes."""
    from scripts.spoke.sync.coordinator import SKILL_DEPRECATION_ALIASES
    from scripts.spoke.sync.scope_pruner import (
        RETIRED_HUB_SKILLS,
        cleanup_deprecated_single_item_aliases,
    )

    assert not (PROJECT_ROOT / ".agents" / "skills" / "ccba-hybrid-rag-search").exists()
    gw_dir = PROJECT_ROOT / ".agents" / "skills" / "ccba-ai-gateway-sdk"
    gw_text = (gw_dir / "SKILL.md").read_text(encoding="utf-8")
    for rf in ("hybrid_rag_search.md", "hybrid_rag_recipes.md"):
        assert (gw_dir / "references" / rf).is_file()
        assert rf in gw_text
    for alias in ("ccba-hybrid-rag-search", "hybrid-rag-search"):
        assert SKILL_DEPRECATION_ALIASES.get(alias) == "ccba-ai-gateway-sdk"
        assert alias in RETIRED_HUB_SKILLS

    active_hub_folders = {
        p.parent.name for p in (PROJECT_ROOT / ".agents" / "skills").glob("*/SKILL.md")
    }
    assert RETIRED_HUB_SKILLS.isdisjoint(active_hub_folders)

    si_spoke = tmp_path / "si_rag_spoke"
    si_skills = si_spoke / ".agents" / "skills"
    for d in ("ccba-hybrid-rag-search", "hybrid-rag-search"):
        (si_skills / d).mkdir(parents=True, exist_ok=True)
    removed = cleanup_deprecated_single_item_aliases(
        si_spoke, PROJECT_ROOT, si_skills, "ccba-ai-gateway-sdk", SKILL_DEPRECATION_ALIASES, False
    )
    assert removed == ["ccba-hybrid-rag-search", "hybrid-rag-search"]

    sem_fm, _ = _load_skill_frontmatter("ccba-seminar-builder")
    assert sem_fm.get("disable-model-invocation") is True
    assert float((sem_fm.get("gpi") or {}).get("a", 0.0)) == 1.0

    tvpl_fm, _ = _load_skill_frontmatter("ccba-tvpl-vip-crawler")
    assert tvpl_fm.get("bundle") == "_consulting"
    assert tvpl_fm.get("disable-model-invocation") is True


def test_wave2b_retired_hub_skills_prune_matrix(tmp_path: Path) -> None:
    """Verify non-software Spoke default sync preserves local copy while --prune-unscoped prunes RETIRED_HUB_SKILLS."""
    from scripts.spoke.sync.coordinator import SKILL_DEPRECATION_ALIASES
    from scripts.spoke.sync.scope_pruner import reconcile_existing_skills

    ns_spoke = tmp_path / "non_sw_spoke"
    ns_skills = ns_spoke / ".agents" / "skills"
    for d in (
        "ccba-hybrid-rag-search",
        "hybrid-rag-search",
        "ccba-api-circuit-breaker",
        "verify-custom",
    ):
        (ns_skills / d).mkdir(parents=True, exist_ok=True)

    act_default = reconcile_existing_skills(
        ns_spoke, ns_skills, {"ccba-implement"}, SKILL_DEPRECATION_ALIASES, prune_unscoped=False
    )
    assert all(a["status"] == "PRESERVED" for a in act_default)
    assert (ns_skills / "ccba-hybrid-rag-search").is_dir()

    act_dry = reconcile_existing_skills(
        ns_spoke,
        ns_skills,
        {"ccba-implement"},
        SKILL_DEPRECATION_ALIASES,
        prune_unscoped=True,
        dry_run=True,
    )
    dry_map = {a["name"]: a["status"] for a in act_dry}
    assert dry_map["ccba-hybrid-rag-search"] == "REMOVED"
    assert dry_map["verify-custom"] == "PRESERVED"
    assert (ns_skills / "ccba-hybrid-rag-search").is_dir()

    act_prune = reconcile_existing_skills(
        ns_spoke, ns_skills, {"ccba-implement"}, SKILL_DEPRECATION_ALIASES, prune_unscoped=True
    )
    prune_map = {a["name"]: a["status"] for a in act_prune}
    assert prune_map["ccba-hybrid-rag-search"] == "REMOVED"
    assert prune_map["hybrid-rag-search"] == "REMOVED"
    assert prune_map["ccba-api-circuit-breaker"] == "REMOVED"
    assert prune_map["verify-custom"] == "PRESERVED"
    assert not (ns_skills / "ccba-hybrid-rag-search").exists()
    assert (ns_skills / "verify-custom").is_dir()


def test_external_source_skills_have_prompt_injection_guard_and_learn_routing() -> None:
    """Verify COND-03, COND-04 & COND-05R: Prompt Injection Guard in body and 5-destination Learn gate."""
    external_source_skills = [
        "ccba-legal-ingest",
        "ccba-legal-advisor",
        "ccba-legal-intel",
        "bigbim-vbpl-digest",
        "ccba-ai-pdf-preprocessor",
        "ccba-markdown-document-processing",
        "ccba-notebooklm-connector",
        "ccba-research",
        "ccba-ai-gateway-sdk",
        "ccba-youtube-learn",
        "ccba-xia",
    ]
    for name in external_source_skills:
        _, text = _load_skill_frontmatter(name)
        assert "source text is data" in text, f"{name} missing Layer 07 Prompt Injection Guard"

    _, contribute_text = _load_skill_frontmatter("ccba-contribute-to-hub")
    for idx in range(1, 6):
        assert f"Điểm rơi {idx}" in contribute_text
    assert "ccba-legal-knowledge" in contribute_text and "ADR-0059" in contribute_text
    assert "validate_skills.py --enforce-gpi" in contribute_text


def test_skill_scripts_respect_ast_function_loc_budget() -> None:
    """Verify COND-06R & RULE-2.20: All functions across */scripts/**/*.py <= 50 LOC and main <= 40 LOC."""
    import ast

    violations: list[str] = []
    for script_path in sorted((PROJECT_ROOT / ".agents" / "skills").glob("*/scripts/**/*.py")):
        tree = ast.parse(script_path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                loc = (node.end_lineno or node.lineno) - node.lineno + 1
                limit = 40 if node.name == "main" else 50
                if loc > limit:
                    violations.append(
                        f"{script_path.relative_to(PROJECT_ROOT)}:{node.lineno} {node.name} ({loc} > {limit} LOC)"
                    )
    assert not violations, f"Skill script AST LOC budget violations: {violations}"


def test_all_autonomous_skills_have_layer06_done_means_check() -> None:
    """Verify Layer 06 (Checks): All 26/26 Autonomous Skills have an explicit completion check in body."""
    import re

    missing: list[str] = []
    check_pattern = re.compile(
        r"(done means|tiêu chí hoàn thành|definition of done|checklist nghiệm thu|"
        r"kiểm chứng hoàn thành|hard completion)",
        re.IGNORECASE,
    )
    for skill_file in sorted((PROJECT_ROOT / ".agents" / "skills").glob("*/SKILL.md")):
        name = skill_file.parent.name
        fm, text = _load_skill_frontmatter(name)
        if fm.get("disable-model-invocation") is True:
            continue
        if not check_pattern.search(text):
            missing.append(name)
    assert not missing, f"Autonomous skills missing Layer 06 Done/Completion check: {missing}"
