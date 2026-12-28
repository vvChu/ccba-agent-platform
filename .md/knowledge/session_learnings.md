# CCBA Active Invariants
> Hub/Spokes|ADR 30-67|[Sử](archive/session_learnings_history.md)|[Wiki](wiki/index.md)|<=10KB

## Miền 1. Kiến Trúc
- **RULE-1.1 [ADR 0057]**:G0->Seams(`packages/*/src/`);G1->T3.GPI=2.5S+2.0K+2.0A-1.5P(<12->2A;>=12->2B;Rit A=1.0).
- *[OLD M23-38] RULE-1.2[ADR 0053 Single-Writer],RULE-1.3[ADR 0035],RULE-1.4[ADR 0033,ADR 0056],RULE-1.5[ADR 0037,ADR 0051],RULE-1.6[ADR 0044]*
- **RULE-1.7 [ADR57]**:evaluate-gpi --json,--existing-tier tier-2b(tier:kernel);audit_skills_hygiene.py;3w(compile_catalog,compile_skills_docs --write,sync_hub_adr_matrix).
- **RULE-1.10 [KISS]**:Seams seam-contracts.yaml(find-seam,compile_catalog --query);_fault_tolerant+hooks(QCAuditPipeline).
- **RULE-1.12 [ADR60]**:Unignore !.agents/teams/;4 Hubs(agent-platform,ai-gateway,legal-knowledge,bim-knowledge).
- **RULE-1.13 [Ext]**:No raw model/IP/paths(check_hardcoded_parameters.py,# ccba:allow-raw-model|ip);choose_model();Maskara detect/redact(0700/0600,O_NOFOLLOW);concat synth secrets;scan_spoke_cleanliness.
- **RULE-1.14 [ADR62]**:assess_catalog_freshness blocks --apply when stale;Kahn(spoke_bootstrap.py).
- **RULE-1.18 [ADR66]**:bundle:_core|_software;scope:hub|spoke|universal;0 rel-link universal->hub/_core->non-_core;required_skills=.agents/skills/.
- **RULE-1.20 [ADR61]**:posture:/seam_ids:;no dangling ADR refs(sync_hub_adr_matrix.py).
- **RULE-1.23 [ADR67]**:classify_pr_door+streak(K>=3/72h|>200L->ONE_WAY_DOOR);validate_tradeoff_card(Core,Invalidation,Hunk#L<=30L);TRADEOFF_CARD_INVALID.
- **RULE-1.24 [ADR46]**:15 ROLE_ID(IDOP-CCBA-WAY);SSOT idop_bridge.py;no ROLE_ID in SystemPrompt.
- **RULE-1.25 [24KB]**:docs/rules/*.md<=24KB(test_rule_invariants.py);sync_layer2_rules rm LEGACY_MONOLITHIC_RULES.
- **RULE-1.26 [Trig]**:Không dùng...(<=180c,ADR-0040);triggers:(score_skill_match);Layer07;5-dest /ccba-contribute-to-hub(TVPLCrawler+SHA-256);SKILL_DEPRECATION_ALIASES.
- **RULE-1.27 [Wave2]**:`_core`->`_software` keeps non-SW sync(`--prune-unscoped`);`mi_ceiling=3500` LF;rm `.skill_versions/`;`CANONICAL_ANCHORS`(30).
- **RULE-1.28 [Wave3]**:Ratchets:AGENTS<=3k;Skills<=72,dmi!=True<=21,model<=13;strict_quarantine;ooxml/harness caps(2027-06-30);0 `.agents/workflows`.

## Miền 2. CI & Chất Lượng
- **RULE-2.1 [Mypy]**:No ignore_errors=true on ccba_harness._*/new internal pkgs(test_rule_invariants.py);3P ignore_missing_imports=true;--preset ci follow-imports=silent.
- **RULE-2.2 [5G]**:lint_visual_parity,validate_legal_spoke,test_converter_regression,verify_all_docs_against_pdf,verify_cross_links.
- **RULE-2.3 [SLA]**:pytest -m fast<=2s/3s CI(test_speed_guard --all-fast --strict)+hypothesis ccba_ci(derandomize=True,max_examples=50);mock jitter/time;test_cli_doc_parity;test_live_docs_integrity(tomli py310).
- **RULE-2.4 [Links]**:SKILL/walkthrough ../../../;references ../../../../&../scripts/;no file:///.
- **RULE-2.5 [ADR58]**:eval_*.json->archetypes.py;VelocitySignalState v2;Holdout pre-commit;allow_mock_simulator=False;_run_pre_eval_guards!=delta;verify-patch --preset skill.
- **RULE-2.9 [Env]**:conftest clears Hub/Legal env;E2E CCBA_SKIP_GIT_PULL=1+SHA-256 spoke_registry;is_ephemeral_spoke_path+is_protected_hub_root.
- **RULE-2.20 [AST]**:fn<=50L,main<=40L,mod<=800L(peer<650L);_LAZY_EXPORTS;NO globals()-cache `_DEPRECATED_SHIMS`;DynamicExportsUnpackViolation;facade parity;2-Edit+MutProof;statechart_anti_lie+BFS;no 2>/dev/null;B009.
- **RULE-2.21 [Hrn]**:20 verify-ccba-*(rglob)+run_harness_evals --all(--ci-matrix,-n auto);covered_sha256(LF)+sync_commit;SKILL_CONTRACT_TEST_PATHS;semantic exit 0|1|2|4|124;$CCBA_HUB_PATH.
- **RULE-2.22 [Mem]**:compact_session_learnings --upsert-rule(10240B)/--append-entry;--compact checks find_dropped_rules!=RULE-X.Y;.md/knowledge/index.md.

## Miền 3. Pháp Lý
- **RULE-3.1 [07/26]**:135/2025/QH15,217/2026/NĐ-CP,207/2026/NĐ-CP,206/2026/NĐ-CP,PCCC 55/24+105/25(!=175/24,15/21,06/21,136/20).
- **RULE-3.2 [ADR 0031]**:T1(part=-100 PDF)->T2(part=-1&docx=1)->T3(part=0).
- **RULE-3.3 [Bảng]**:Strip ^[0-9]+[)\.]\s*;| :--- |.
- **RULE-3.4 [ADR59]**:Sync CONTEXT,taxonomy,SKILL(7 lvl 1812/QĐ-BXD);ImmutableSpanMasker.unmask() trims newlines.
- **RULE-3.5 [Links]**:validate_docs forbids file:/// & .gitignore targets->backticks;lint post-add.

## Miền 4. Điều Phối
- **RULE-4.1 [Entry]**:Issue->/ccba-new-feature #<id>(!=/ccba-implement).
- **RULE-4.2 [Slash]**:catalog.yaml(command:/...);ALLOWED_HOST_COMMANDS(/plan|/teamwork|/swarm);no bare /cmd(SLASH_CMD_RE).
- **RULE-4.3 [Exit]**:Split flags(--compare,--port,--improve,--copy-raw);MODES.md.
- **RULE-4.4 [AI PR]**:audit_pr_comments.py --repo;Copilot;CodeRabbit(Actionable:[1-9]\d*;NO_AI_REVIEW 0/--require-review 3).
- **RULE-4.8 [Triage]**:AI advisory only,no auto-merge(door-triage);update_arch_stats.py.
- **RULE-4.16 [2P]**:P1(APPROVE_PLAN)->P2(APPROVE);ccba-grilling B0;canary_verdict;0-headroom:frozen hunks+LF tokens.
- **RULE-4.17 [3W]**:RO+AUDIT_BASE_SYSTEM_PROMPT(8t,--no-tools patch_fast/audit_direct);COND-XX+file:line;test_cli_contract_parity.
- **RULE-4.18 [Clean]**:ADR/OBE->not_planned|completed;upstream_evaluator(120d,COMMERCIAL_LICENSED,partial->ADOPTED)+compile_skills.
- **RULE-4.19 [WD]**:90s/+45s,no MCP/search;AutoSynth(2t);COND-DEGRADED-REASONING;_auto_discover_resume_session_id(!=Plan->Code);never overwrite grok_*.md.
- **RULE-4.20 [Peer]**:Strict YAML+reviewed_sha256(__DELETED__);L1 Gate(verify-patch+door-triage,Plan!=Code);signoff/audit_direct local-coder->copilot(!=grok sticky)+4t+resume<=56k;audit_plan/arch_audit high;co-review fork+ProfileTelemetryItem.session_id(quorum fail-closed!=ambig/Plan);`[PREFLIGHT-COST-GUARD]`(4-AND Pass2+ heavy->signoff_diff,--force);CD[60..21600s]+ACCOUNT_FORBIDDEN 3s/4h+402 4h;Reasoning-First;dedup 900s;REFUSAL 1x/1800s;MCP ccba-peer(960s,3ch);rag:8005->[FALLBACK].
- **RULE-4.21 [WT]**:Dirty main->worktree origin/<def>(rm pre-merge,`gh pr merge &&` del-br,REST PUT /merge,--enforce-tradeoff-card);CCBA_SKIP_GIT_PULL=1 sync_spoke;env -u DATABASE_URL pytest;<=2 sub,>=3 RO run_workflow.
- **RULE-4.22 [Ablation]**:A/B via `run_workflow`+blinded `ccba-peer`(`audit_direct`,no_tools,0-reg);watch `TOKEN:` in sanitize_review_diff;exact Tradeoff Card labels.
- **RULE-4.23 [AutoCtx]**:`_peer_prompt_context.py`(`CCBA_PEER_AUTO_CONTEXT=0`):24KB strict prod-first diff(summary<=min(B,2048,max(256,B//6)),`target_files` intra-tier+untracked[:32] prio,excl `docs/index.html`/`*.min.*`/`*.map` via `is_excluded_peer_artifact_path`)/12KB anchors;<=40960B local;try/except `prepare_effective_prompt_file`.

## Miền 5. Hạ Tầng
- **RULE-5.1 [VIP]**:~/.gemini/antigravity/chrome_vip:9222;setDownloadBehavior /json/version.
- **RULE-5.2 [Win]**:hooks.json {}+IsReadOnly=$true;integration>=60s.
- **RULE-5.3 [TVPL]**:/,:,- ->space(quote_plus);CookieVault(XDG 0600 Fernet);CF(is False!=None).
- **RULE-5.8 [Think]**:enable_thinking:False/floor;local-instruct|local-coder;G3/4 maxOutputTokens 256/2k/8k/16k/32k(!=minimal G4).
- **RULE-5.9 [vLLM]**:~/.cache/vllm Inductor;--reasoning-parser&--tool-call-parser.
- **RULE-5.11 [GH]**:gh view --json;PATCH gh api(!=pr edit);--body-file/jq;pull_request_template.md;sanitize_review_diff --check;CI->schedule.
- **RULE-5.12 [Env]**:.venv/bin/python;wt PYTHONPATH=packages/ccba-harness/src;AGY HTTP_PROXY blocks :8005|:8045|:8090->stdio MCP;NO_PROXY=127.0.0.1,localhost;~/.grok/config.toml grok-4.7 ctx=256k.
- **RULE-5.13 [OOXML]**:PYMUPDF_MESSAGE=fd:2+_get_fitz();.xlsx xl/media/*>2MiB;ParsedOOXMLPackage(secure XML+clone_root),OPC normpath,.rels,ZipInfo 1980.

## Miền 6. UCG
- **RULE-6.1 [Alias]**:Ban "Viện IBST"|"Trung tâm CCBA"|"CCBA/TT BIM"->"Viện"|"IBST"|"CCBA"|"IBST - CCBA";fail-closed+pop legacy_key.
- **RULE-6.2 [UCG]**:index_idop_kb.py->governance_drift_report.json(v"1.1");allocation_share(495,13tỷ);Ghost(>=0.95)/WIP;iso_week_bounds_ict;ctx.corpus.
