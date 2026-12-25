# CCBA Active Invariants
> Hub/Spokes|ADR 30-67|[Sử](archive/session_learnings_history.md)|[Wiki](wiki/index.md)|<=10KB

## Miền 1. Kiến Trúc
- **RULE-1.1 [ADR 0057]**:G0->Seams(packages/*/src/);G1->T3.GPI=2.5S+2.0K+2.0A-1.5P(<12->2A;>=12->2B;Rit A=1.0).
- *[OLD M23-38] RULE-1.2[ADR 0053 Single-Writer],RULE-1.3[ADR 0035],RULE-1.4[ADR 0033,ADR 0056],RULE-1.5[ADR 0037,ADR 0051],RULE-1.6[ADR 0044]*
- **RULE-1.7 [ADR57]**:evaluate-gpi --json,--existing-tier tier-2b(tier:kernel);audit_skills_hygiene.py;3w(compile_catalog.py,compile_skills_docs.py --write,sync_hub_adr_matrix.py).
- **RULE-1.10 [KISS]**:Seams seam-contracts.yaml(find-seam,compile_catalog.py --query);_fault_tolerant+hooks(QCAuditPipeline).
- **RULE-1.12 [ADR60]**:Unignore !.agents/teams/;4 Hubs(ccba-agent-platform,ccba-ai-gateway,ccba-legal-knowledge,ccba-bim-knowledge).
- **RULE-1.13 [Ext]**:No raw model/IP/paths(CCBA_BRAIN_MIRROR_DIR,check_hardcoded_parameters.py,# ccba:allow-raw-model|ip);choose_model()->tier-ocr|fast|reasoning|local/embedding-default;Maskara detect_secrets_in_text & redact_secrets_and_pii(0700/0600,surrogateescape dec/enc,O_NOFOLLOW/fchmod/win32 S_IWRITE,no bare "[",covering-span union);concat synth test secrets;scan_spoke_cleanliness.
- **RULE-1.14 [ADR62]**:assess_catalog_freshness blocks --apply when stale;Kahn(spoke_bootstrap.py).
- **RULE-1.18 [ADR66]**:bundle:_core|_software;scope:hub|spoke|universal;0 rel-link universal->hub/_core->non-_core(all subpaths,inline+$CCBA_HUB_PATH);required_skills=.agents/skills/.
- **RULE-1.20 [ADR61]**:posture:/seam_ids:;no dangling ADR refs(sync_hub_adr_matrix.py).
- **RULE-1.23 [ADR67]**:classify_pr_door+streak(K>=3/72h|>200L->ONE_WAY_DOOR,+walkthrough.md);validate_tradeoff_card(Core,Invalidation,Hunk#L<=30L);TRADEOFF_CARD_INVALID.
- **RULE-1.24 [ADR46]**:15 ROLE_ID(IDOP-CCBA-WAY);Hub SSOT idop_bridge.py;no ROLE_ID in SystemPrompt.
- **RULE-1.25 [24KB]**:docs/rules/*.md<=24KB(test_rule_invariants.py);sync_layer2_rules rm LEGACY_MONOLITHIC_RULES(is_symlink()|exists()).
- **RULE-1.26 [Trig]**:Không dùng...(<=180c,ADR-0040);description/triggers:(score_skill_match,STAY_OFF_ROUTING_MATRIX);Layer07;5-dest /ccba-contribute-to-hub(TVPLCrawler+SHA-256);SKILL_DEPRECATION_ALIASES.
- **RULE-1.27 [Wave2]**:Cross-bundle demote(`_core`->`_software`) keeps non-SW sync(`DEPRECATED_REPLACED` if target synced,else `RETIRED_HUB_SKILLS` `REMOVED` on `--prune-unscoped`,CI disjoint);`mi_ceiling=3500` LF(`test_real_codebase_skill_token_budget_ratchet`);rm `.skill_versions/` post-delete;`CANONICAL_ANCHORS`(30) immutable.
- **RULE-1.28 [Wave3]**:4 CI Health Ratchets:AGENTS.md<=3000+symmetric `## Core Invariants`;Skills 1:1(`portals.yaml==index.html==**/SKILL.md`)<=72,dmi!=True<=21,model-only<=13,0 dmi=False in token baseline;strict_quarantine=True+legacy_bypasses==[];ccba_ooxml(22+59 shims)&ccba_harness(32+218 shims,governance=47,sunset 2027-06-30).

## Miền 2. CI & Chất Lượng
- **RULE-2.1 [Mypy]**:No ignore_errors=true on ccba_harness._* or new internal pkgs(test_rule_invariants.py);3P ignore_missing_imports=true(pyproject.toml);--preset ci->mypy packages/*/src --follow-imports=silent;opt yaml_mod:Any=None.
- **RULE-2.2 [5G]**:lint_visual_parity,validate_legal_spoke,test_converter_regression,verify_all_docs_against_pdf,verify_cross_links.
- **RULE-2.3 [SLA]**:pytest -m fast<=2s/3s CI(`test_speed_guard.py --all-fast --strict -o junit_duration_report=total`,fail-closed total==0/no time/fail/timeout)+hypothesis ccba_ci(derandomize=True,max_examples=50);Popen!=mp spawn(PYTHONPATH shadows tests/);CCBA_TEST_LIVE_SIBLING_SPOKES=1;filter git ?? orphans;mock jitter/time in rate-limit tests;test_cli_doc_parity.py;test_live_docs_integrity(fences,tomli py310);arch_stats SEAM_CARD_COUNT.
- **RULE-2.4 [Links]**:SKILL.md&reports/walkthrough.md ../../../;references/*.md ../../../../&../scripts/;no file:///.
- **RULE-2.5 [ADR58]**:eval_*.json->archetypes.py(no fallback NĐ30/general);VelocitySignalState v2;Holdout pre-commit;allow_mock_simulator=False;audit_skill_effectiveness+run_eval_pipeline;_run_pre_eval_guards!=delta;verify-patch --preset skill.
- **RULE-2.9 [Env]**:conftest.py clears Hub/Legal env;E2E CCBA_SKIP_GIT_PULL=1+SHA-256 spoke_registry.yaml;is_ephemeral_spoke_path+is_protected_hub_root.
- **RULE-2.20 [AST]**:fn<=50L,main<=40L,mod<=800L(peer<650L,0 # ccba:quarantine in harness);_LAZY_EXPORTS+_probe_lazy_export_symbol;NEVER globals()-cache `_DEPRECATED_SHIMS`+`if TYPE_CHECKING: X as X`;DynamicExportsUnpackViolation;visit_Call dynamic imports(args[1],level-1);facade parity(governance.py);parse_markdown_frontmatter;2-Edit+MutProof;statechart_anti_lie+BFS;no 2>/dev/null;B009!=attr.
- **RULE-2.21 [Hrn]**:20 verify-ccba-* & run_harness_evals --all(--ci-matrix,-n auto --dist=loadfile);covered_sha256(LF)+sync_commit origin/main;SKILL_CONTRACT_TEST_PATHS(-c pyproject.toml);wiki/index.md;--semantic-exit-codes 0|1|2|4|124;$CCBA_HUB_PATH.
- **RULE-2.22 [Mem]**:compact_session_learnings.py --upsert-rule(10240B)/--append-entry;--compact checks find_dropped_rules!=RULE-X.Y,_rebase_archive_links;.md/knowledge/index.md.

## Miền 3. Pháp Lý
- **RULE-3.1 [07/26]**:135/2025/QH15,217/2026/NĐ-CP,207/2026/NĐ-CP,206/2026/NĐ-CP(!=175/24,15/21,06/21).
- **RULE-3.2 [ADR 0031]**:T1(part=-100 PDF)->T2(part=-1&docx=1)->T3(part=0).
- **RULE-3.3 [Bảng]**:Strip ^[0-9]+[)\.]\s*;| :--- |.
- **RULE-3.4 [ADR59]**:Sync CONTEXT.md,canonical_construction_taxonomy.yaml,SKILL.md(7 levels 1812/QĐ-BXD);ImmutableSpanMasker.unmask() trims original.count("\n").
- **RULE-3.5 [Links]**:validate_docs.py forbids file:/// & .gitignore targets(extracted_docs/*,peer_exchange/*.md)->backticks;lint post-add.

## Miền 4. Điều Phối
- **RULE-4.1 [Entry]**:Issue->/ccba-new-feature #<id>(!=/ccba-implement).
- **RULE-4.2 [Slash]**:catalog.yaml(command:/...);ALLOWED_HOST_COMMANDS(/plan|/teamwork|/swarm);no bare/post-backtick /cmd(SLASH_CMD_RE,avoid `cmd`/nh);Mode->L3.
- **RULE-4.3 [Exit]**:Split flags(--compare,--port,--improve,--copy-raw);MODES.md.
- **RULE-4.4 [AI PR]**:audit_pr_comments.py --repo;Copilot(Changes recommended/COMMENTED);CodeRabbit(Actionable comments posted:[1-9]\d*;NO_AI_REVIEW [WARN] 0/--require-review 3).
- **RULE-4.8 [Triage]**:AI advisory only,no auto-merge(door-triage);update_arch_stats.py.
- **RULE-4.16 [2P]**:P1(APPROVE_PLAN)->P2(APPROVE);ccba-grilling B0;canary_verdict;0-headroom:frozen hunks+count_skill_tokens_lf.
- **RULE-4.17 [3W]**:RO+AUDIT_BASE_SYSTEM_PROMPT(max_turns=8,--no-tools patch_fast/audit_direct);COND-XX(ADOPT_AS_IS|ADOPT_ADAPTED|REBUT_WITH_EVIDENCE+file:line);test_cli_contract_parity.py.
- **RULE-4.18 [Clean]**:ADR/OBE->not_planned|completed;upstream_evaluator(120d,COMMERCIAL_LICENSED,partial->ADOPTED,evaluate_triage_gate()==SKIP)+compile_skills(...,include_references=True).
- **RULE-4.19 [WD]**:90s/+45s,no GROK_BACKEND_SEARCH/MCPS;AutoSynth(max_turns=2);COND-DEGRADED-REASONING;_auto_discover_resume_session_id(!=Plan->Code,<=3P,blk==0);>400L/>20KB;dedup status.json;never overwrite grok_*.md.
- **RULE-4.20 [Peer]**:Strict YAML(prose #/`/@)+reviewed_sha256({}!=None,__DELETED__,excl peer_exchange/);L1 Gate(verify-patch+door-triage+non_reasoning_review,Plan!=Code);co_review->code_review;signoff 4t+resume<=56k+CD[60..21600s]+ACCOUNT_FORBIDDEN 15s/4h(!=proxy403);failover_overhead(omit 0)+wall_s;Reasoning-First audit_plan/code_review;dedup 900s(--force);REFUSAL 1x/1800s;WARN-FUTURE-TS>60s;MCP ccba-peer(bg,960s,3ch);rag:8005->[FALLBACK].
- **RULE-4.21 [WT]**:Dirty main->git worktree from origin/<def>(fetch --prune,rm pre-merge,REST PUT /pulls/N/merge,door-triage --enforce-tradeoff-card);CCBA_SKIP_GIT_PULL=1 sync_spoke --prune-unscoped;env -u DATABASE_URL pytest;<=2 sub,>=3 RO run_workflow;grep skips .md/scratch/backups/.
- **RULE-4.22 [Ablation]**:Sandbox-safe A/B via `run_workflow`(research,`parallel<=3`,token-matched `<=5%` LF delta)+cross-family blinded `ccba-peer`(`audit_direct`,`no_tools=true`,shuffled X/Y)+0-regression per-probe cut rule;check `sanitize_review_diff` regex on docstrings(`TOKEN:`);`door-triage` card requires exact `Core Invariant`/`Invalidation Condition`/`Git Hunk Reference`(`<=30L`).
- **RULE-4.23 [AutoCtx]**:`_peer_prompt_context.py`(PR#1149,`CCBA_PEER_AUTO_CONTEXT=0` in dedup key+`merge-base` SHA in digest):`24KB` strict prod-first diff(`target_ref=="HEAD"`->noop;trailer counted;symlink/secret refused;5/6/None)/`12KB` anchors(clamp->omitted;7 on `>=3`/0 omitted);`<=40960B` local post-check;global `Anti-duplicate-read`;`try/except` ONLY on `prepare_effective_prompt_file`(preserve `test_peer:2467/2484`);cp worktree `grok_review_*` pre-rm.

## Miền 5. Hạ Tầng
- **RULE-5.1 [VIP]**:~/.gemini/antigravity/chrome_vip:9222;setDownloadBehavior /json/version.
- **RULE-5.2 [Win]**:hooks.json {}+IsReadOnly=$true;integration>=60s.
- **RULE-5.3 [TVPL]**:/,:,- ->space(quote_plus,no %2F);CookieVault(XDG 0600 Fernet);CF(is False!=None).
- **RULE-5.8 [Think]**:enable_thinking:False/floor;local-instruct|local-coder;G3/4 maxOutputTokens 256/2k/8k/16k/32k(!=minimal G4,/v1/responses).
- **RULE-5.9 [vLLM]**:~/.cache/vllm Inductor;--reasoning-parser&--tool-call-parser.
- **RULE-5.11 [GH]**:gh issue/pr view --json;PATCH gh api(!=gh pr edit);--body-file/<<'EOF'+jq(!=double-quoted backticks);pull_request_template.md(test_rule_invariants.py);sanitize_review_diff --base origin/main --head HEAD --check;CI->schedule;--dist=loadfile -n 4.
- **RULE-5.12 [Env]**:.venv/bin/python;wt CLI PYTHONPATH=packages/ccba-harness/src;AGY run_command HTTP_PROXY blocks :8005|:8045|:8090->stdio MCP(ccba-peer,ccba-legal-rag);host NO_PROXY=127.0.0.1,localhost.
- **RULE-5.13 [OOXML]**:PYMUPDF_MESSAGE=fd:2+_get_fitz();.xlsx guard xl/media/*>2MiB;[XREF] CAD;ParsedOOXMLPackage(make_secure_xml_parser+clone_root),OPC posixpath.normpath,.endswith(".rels"),ZipInfo 1980-01-01.

## Miền 6. UCG
- **RULE-6.1 [Alias]**:Ban "Viện IBST"|"Trung tâm CCBA"|"CCBA/TT BIM"->"Viện"|"IBST"|"Viện KHCN Xây dựng (IBST)"|"CCBA"|"IBST - CCBA";fail-closed+existing_map.pop(legacy_key,None).
- **RULE-6.2 [UCG]**:index_idop_kb.py->governance_drift_report.json(v"1.1") in .md/governance_constitution/;allocation_share(495,13tỷ);Ghost(>=0.95)/WIP;iso_week_bounds_ict;ctx.corpus.
