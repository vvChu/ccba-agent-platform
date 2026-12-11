# CCBA Active Invariants
> Hub/Spokes|ADR 30-67|[Sử](archive/session_learnings_history.md)|[Wiki](wiki/index.md)|<=10KB

## Miền 1. Kiến Trúc
- **RULE-1.1 [ADR 0057]**:G0->Seams(packages/*/src/);G1->T3.GPI=2.5S+2.0K+2.0A-1.5P(<12->2A;>=12->2B;Rit A=1.0).
- *[OLD M23-38] RULE-1.2[ADR 0053 Single-Writer],RULE-1.3[ADR 0035],RULE-1.4[ADR 0033,ADR 0056],RULE-1.5[ADR 0037,ADR 0051],RULE-1.6[ADR 0044]*
- **RULE-1.7 [ADR57]**:evaluate-gpi --json(ArchitectureTier.value,allow_standalone_skill,preserved_by_hysteresis),--existing-tier tier-2b(tier:kernel,!=--s..--p);audit_skills_hygiene.py;3w(compile_catalog.py,compile_skills_docs.py --write,sync_hub_adr_matrix.py).
- **RULE-1.10 [KISS]**:Seams seam-contracts.yaml(`find-seam`,compile_catalog.py --query);_fault_tolerant+hooks(QCAuditPipeline).
- **RULE-1.12 [ADR60]**:Unignore !.agents/teams/;4 Hubs(ccba-agent-platform,ccba-ai-gateway,ccba-legal-knowledge,ccba-bim-knowledge).
- **RULE-1.13 [Ext]**:!=raw model/IP/const(CCBA_BRAIN_MIRROR_DIR,check_hardcoded_parameters.py;"Z:"+r"\..." spoke_leak);choose_model()->tier-ocr|fast|reasoning|local/embedding-default;_workspace_roots;detect_secrets_in_text(MCP,!=PII QCVN 10.x.y.z)+_scan_value(BaseModel/async,raise ValueError);redact_secrets_and_pii(XDG_STATE_HOME/ccba-mcp 0700/0600,PII_REGEX_PATTERNS,3d,# ccba:allow-raw-model,# ccba:allow-raw-ip,_parameter_cleanliness is_py=True+_LIVING_DOC_BANNED_TOKENS disjoint!=ocr/3.1-flash-lite/4-8,scan_spoke_cleanliness).
- **RULE-1.14 [ADR62]**:assess_catalog_freshness ≠--apply stale;Kahn(spoke_bootstrap.py).
- **RULE-1.18 [ADR66]**:bundle:_core|_software;scope:hub|spoke|universal;required_skills=.agents/skills/.
- **RULE-1.20 [ADR61]**:posture:/seam_ids:;!=ADR ∅file(sync_hub_adr_matrix.py).
- **RULE-1.23 [ADR67]**:classify_pr_door+streak(K>=3/72h|>200L->ONE_WAY_DOOR,+walkthrough.md);validate_tradeoff_card(Core,Invalidation,Hunk#L<=30L);_evaluate_one_way_card(TRADEOFF_CARD_INVALID,4/1).
- **RULE-1.24 [ADR46]**:15 ROLE_ID(IDOP-CCBA-WAY,ADR60);SSOT idop_bridge.py;!=ROLE_ID->SystemPrompt(ADR40).
- **RULE-1.25 [24KB]**:Rules≤24KB;sync_layer2_rules rm LEGACY_MONOLITHIC_RULES(is_symlink()|exists()).
- **RULE-1.26 [Trig]**:Không dùng...(<=180c,ADR-0040);description/triggers:(score_skill_match,STAY_OFF_ROUTING_MATRIX);Layer07;5đ /ccba-contribute-to-hub(TVPLCrawler+SHA-256);re-grad:univ(test_universal_skills_pr_routing_contract),!=dup triggers:,SKILL_DEPRECATION_ALIASES.

## Miền 2. CI & Chất Lượng
- **RULE-2.1 [Mypy]**:!=ignore_errors=true(0 ccba_harness._*);3P ignore_missing_imports=true(pyproject.toml);--preset ci->mypy packages/*/src --follow-imports=silent;!=--target pkg;opt yaml_mod:Any=None(types-PyYAML).
- **RULE-2.2 [5G]**:lint_visual_parity,validate_legal_spoke,test_converter_regression,verify_all_docs_against_pdf,verify_cross_links.
- **RULE-2.3 [SLA]**:pytest -m fast<2s;test_cli_doc_parity.py;!=scripts/tests/.
- **RULE-2.4 [Links]**:SKILL.md&reports/walkthrough.md ../../../;references/*.md ../../../../&../scripts/;!=file:///.
- **RULE-2.5 [ADR58]**:eval_*.json->archetypes.py(UNCONFIGURED,!=fallback NĐ30/general);VelocitySignalState v2(SHA256+FailureKind);locked;Holdout pre-commit;allow_mock_simulator=False;_turn_stream+_turn_probes+_fleet_scanner(NO_DATA/HTML-0tok,sys.modules)+audit_skill_effectiveness(miner.__all__,--sync-ledger 360m/0fn,Terminal!=Router);Top5 N=12;run_eval_pipeline(auto_tune->domain,AutoItemScorer:assert+cache+fail-closed dict/unsup);economy(relative_to.parts);_run_pre_eval_guards !=delta;verify-patch --preset skill.
- **RULE-2.9 [Env]**:conftest.py -env Hub/Legal;E2E CCBA_SKIP_GIT_PULL=1+SHA-256 spoke_registry.yaml;is_ephemeral_spoke_path+is_protected_hub_root !=/tmp spoke wt-hub-*.
- **RULE-2.20 [AST]**:fn<=50L,main<=40L,mod<=800L(6 peer<650L->_peer_*.py;0 # ccba:quarantine,0/7={});_LAZY_EXPORTS Assign+_probe_lazy_export_symbol(!=3P/MONOREPO_ROOT_MODULES);min/3<25ms;parse_markdown_frontmatter;2-Edit+MutProof;statechart_anti_lie(-->fc,in_note,out,3d,<=20e)+BFS;SAFE_STRINGS(refs);!=2>/dev/null;design/iac;facade:clear/update;B009!=attr(Any=_peer_mod).
- **RULE-2.21 [Hrn]**:scripts/tests/__init__.py->tests/;20 verify-ccba-*(--type lib|skill,0HTTP;stage<git checkout --;pkg/.agents/skills/)&run_harness_evals.py --all(--ci-matrix,-n auto --dist=loadfile,PYTEST_XDIST_WORKER,-tests/spoke/),covered_sha256(LF)+sync_commit origin/main(check_harness_git_provenance is-ancestor+clean_env,1c/--squash,dogfood);SKILL_CONTRACT_TEST_PATHS(11->skill|ci+evals+.agents/AGENTS.md+dedupe;git top+-c pyproject.toml+--self-heal,Hub fail-closed,Spoke stderr,mut<1.5.1/tok);wiki/index.md;cli/_envelope.py(--semantic-exit-codes 0|1|2|4|124);7x coord;$CCBA_HUB_PATH.
- **RULE-2.22 [Mem]**:compact_session_learnings.py --upsert-rule(10240B,tags+hdrDEP)/--append-entry(history|log);--compact(find_dropped_rules)!=RULE-X.Y(--allow-rule-drop-ids),_rebase_archive_links;.md/knowledge/index.md.

## Miền 3. Pháp Lý
- **RULE-3.1 [07/26]**:135/2025/QH15,217/2026/NĐ-CP,207/2026/NĐ-CP,206/2026/NĐ-CP(!=175/24,15/21,06/21).
- **RULE-3.2 [ADR 0031]**:T1(part=-100 PDF)->T2(part=-1&docx=1)->T3(part=0).
- **RULE-3.3 [Bảng]**:Khử ^[0-9]+[)\.]\s*;| :--- |.
- **RULE-3.4 [ADR59]**:Sync(CONTEXT.md,canonical_construction_taxonomy.yaml,SKILL.md) 7 bậc(1812/QĐ-BXD);ImmutableSpanMasker.unmask() trim original.count("\n").
- **RULE-3.5 [Links]**:validate_docs.py(p.relative_to(docs_dir).parts)!=file:///&.gitignore(extracted_docs/*,peer_exchange/*.md)!=untracked|ignored->``(reports/*,peer_exchange/*),lint post-add.

## Miền 4. Điều Phối
- **RULE-4.1 [Entry]**:Issue->/ccba-new-feature #<id>(!=/ccba-implement).
- **RULE-4.2 [Slash]**:catalog.yaml(command:/...);ALLOWED_HOST_COMMANDS(/plan|/teamwork|/swarm);references/*.md!=/;!=/<word> backtick(SLASH_CMD_RE);!=sub-list 1./Step(-(1));Mode Dispatch->L3.
- **RULE-4.3 [Exit]**:Tách cờ(--compare,--port,--improve,--copy-raw);MODES.md.
- **RULE-4.4 [AI PR]**:audit_pr_comments.py --repo(2p+raw_decode,isascii+API);Copilot(Changes recommended/COMMENTED);CodeRabbit(Actionable comments posted:[1-9]\d* pre-wt/cmd-ack;NO_AI_REVIEW [WARN] 0/--require-review 3;<10*->@coderabbitai review 1/h).
- **RULE-4.8 [Triage]**:AI advisory,!=auto-merge(door-triage);update_arch_stats.py(L1).
- **RULE-4.16 [2P]**:P1(APPROVE_PLAN)->P2(APPROVE);ccba-grilling B0;canary_verdict;spread>abs(delta)->inconclusive;0-headroom:frozen hunks+count_skill_tokens_lf(str) pre-P1.
- **RULE-4.17 [3W]**:RO+AUDIT_BASE_SYSTEM_PROMPT(max_turns=8,--no-tools patch_fast/audit_direct);COND-XX(ADOPT_AS_IS/ADOPT_ADAPTED/REBUT_WITH_EVIDENCE+file:line);test_cli_contract_parity.py.
- **RULE-4.18 [Clean]**:N=76,ADR/OBE->not_planned|completed;upstream_evaluator(120d,is-shallow-repository,gh api,COMMERCIAL_LICENSED licensed_use|v2:/8g,resolve_upstream_resources **/SKILL.md,partial->ADOPTED+item SHA!=repo bump,evaluate_triage_gate()==SKIP)+compile_skills(...,include_references=True).
- **RULE-4.19 [WD]**:90s,-\x00,+45s,-GROK_BACKEND_SEARCH/MCPS;AutoSynth(max_turns=2);COND-DEGRADED-REASONING;_auto_discover_resume_session_id(!=Plan->Code T1/2,<=3P blk==0),>400L/>20KB,dedup status.json,-o,!=>grok_*.md.
- **RULE-4.20 [Peer]**:Envelope extra="forbid"+ts str|None=None(write-time UTC,door_policy aware+<=300s skew+signoff_diff lineage<=5h/no-ambig-sid/no-Combined/root-code_review);L1 AGENTS.md Post-Impl Gate(verify-patch+door-triage <files...>,Plan!=Code);retrying_idx==len-1+active_model status.json;signoff carbon-high+resume<=18k+CD[60..21600s];dedup(~/.grok/.ccba_dispatch_receipts.json,900s,<=256f/16M,--force);MODEL_REFUSAL(!=AutoSynth;2/30m->15m CD,_peer_refusal_guard.py,TTL<=0 non-clobber,max_exp);[TURN BUDGET] trailer(!=sys_prompt KV);mcp(ccba-peer fd1->2,bg,960s,_WorkspaceLocks+2s);legal_rag.v1 :8005->[FALLBACK]|ADR61,!=__init__;scaffold LF+gitig;eff ts!=mtime.
- **RULE-4.21 [WT]**:main!=HEAD/WIP->git worktree origin/<def>+fetch --prune(rm pre-merge,REST PUT /pulls/N/merge,door-triage --enforce-tradeoff-card);CCBA_SKIP_GIT_PULL=1 sync_spoke --prune-unscoped(/tmp/wt-*,diff --ignore-space-at-eol!=CRLF);env -u DATABASE_URL pytest(!=.env);<=2 sub,>=3 RO run_workflow,swarm->apply_worker_patch.py;grep!=.md/scratch/backups/.

## Miền 5. Hạ Tầng
- **RULE-5.1 [VIP]**:~/.gemini/antigravity/chrome_vip:9222;setDownloadBehavior /json/version.
- **RULE-5.2 [Win]**:hooks.json {}+IsReadOnly=$true;integration>=60s.
- **RULE-5.3 [TVPL]**:/,:,- ->space(quote_plus,!=IIS %2F);CookieVault(XDG,0600 Fernet,!=expires<=0);CF(is False!=None).
- **RULE-5.8 [Think]**:enable_thinking:False/max_tokens floor;local-instruct|local-coder;G3/4 maxOutputTokens->256/2k/8k/16k/32k(!=minimal G4,pre+deploy,guard gemini,/v1/responses input).
- **RULE-5.9 [vLLM]**:~/.cache/vllm Inductor;--reasoning-parser&--tool-call-parser.
- **RULE-5.11 [GH]**:gh issue/pr view --json;PATCH gh api(!=gh pr edit);.allow_auto_merge;HTTPS wf->gh auth refresh -s workflow;CI->schedule(240->60s)/--watch;pull_request_template.md;gh project field-list;sanitize_review_diff --base origin/main --head HEAD --check(+tests/,!=sk-*|env>=8c->concat);ARM64;--dist=loadfile -n 4.
- **RULE-5.12 [Env]**:.venv/bin/python;wt CLI->PYTHONPATH=packages/ccba-harness/src;conftest !--version/--help&-c "import pytest";AGY run_command HTTP_PROXY(400/403 :8005|:8045|:8090,Turbo)!=NO_PROXY,stdio(ccba-peer,ccba-legal-rag+RAG_SERVICE_TOKEN)+microsoft-learn(url);host:NO_PROXY=127.0.0.1,localhost.
- **RULE-5.13 [OOXML]**:PYMUPDF_MESSAGE=fd:2+_get_fitz()(#754);.xlsx!=xl/media/*>2MiB+active_rows;[XREF].dwg/.dxf(<=12Kc);PDF CAD(>=40L,>=50% 1-2c);ParsedOOXMLPackage(make_secure_xml_parser+clone_root,1pkg/spy),OPC posixpath.normpath,.name.lower().endswith(".rels")(_rels/.rels suffix==""),ZipInfo 1980-01-01,last_diagnostics=[].

## Miền 6. UCG
- **RULE-6.1 [Alias]**:!="Viện IBST"|"Trung tâm CCBA"|"CCBA/TT BIM"->"Viện"|"IBST"|"Viện KHCN Xây dựng (IBST)"|"CCBA"|"IBST - CCBA";(list_name,key_field,legacy_exact_string) fail-closed+existing_map.pop(legacy_key,None).
- **RULE-6.2 [UCG]**:index_idop_kb.py->governance_drift_report.json(v"1.1",superseded|replacement_statutes[],impacted_metrics[],authority_signoff_role)(.md/governance_constitution/),allocation_share(495,13tỷ),Ghost(>=0.95)/WIP(#S1..#Sn),iso_week_bounds_ict,ctx.corpus.
