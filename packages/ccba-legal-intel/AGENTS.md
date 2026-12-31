# ccba-legal-intel Package Guidance

Autonomous Vietnamese construction legal intelligence, TVPL crawl coordination, and AST checklist generation.

- **Public Deep Seams**:
  - Core Seams: `from ccba_legal import LegalKnowledgeEngine, LegalIntelPipeline, LegalProcessor, LegalSyncEngine, LegalRegistryManager, LegalGroundingGate, OKFBundlePackager, DocxCanonicalSanitizer, DynamicStatutoryResolver, CurrencyCard, scan_docx_table_units_and_dom` (`LegalKnowledgeEngine` atomic methods: `search`, `get_document`, `get_clause`, `get_table`, `get_template`, `get_annex`, `get_figure`, `list_bundle_assets`).
  - Cloud Ingestion Seam: `from ccba_legal.sync import GoogleDriveIngestor`.
  - Canonical Lexicon Seam: `from ccba_legal.lexicon import CanonicalTerm, DataDictionarySpec, LexiconHarvester, ImmutableSpanMasker, CanonicalTermNormalizer, FacetedDisambiguationEngine, NationalConstructionIdInfo, parse_national_construction_id`.
  - Legal RAG MCP Seam (`ccba-legal-rag`, 10 tools): `from ccba_legal.mcp_server import run_legal_mcp_cli, serve_legal_mcp, search_legal_corpus_tool, validate_legal_citation_tool, inspect_vector_stats_tool, inspect_document_preview_tool, get_legal_clause_tool, get_legal_table_tool, get_legal_template_tool, get_legal_annex_tool, get_legal_figure_tool, list_bundle_assets_tool`.

- **CLI Commands**: `ccba-legal mcp` (pure-stdlib stdio MCP server `ccba-legal-rag`).

- **Contracts**:
  - Chrome CDP crawlers MUST use `TVPLSessionMutex` and `CookieVault` to prevent session conflict and rate limits.
  - Google Drive operations MUST initialize API credentials through `ccba_legal.sync.drive_client.get_drive_service` factory, never directly instantiating client libraries.
- **Scoped Tests**: `pytest packages/ccba-legal-intel/tests`
