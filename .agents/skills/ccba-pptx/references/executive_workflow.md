# CCBA Executive / Town Hall Native PPTX Workflow (6-Phase Adaptive + 06 Guardrails)

## 1. Two Official CCBA Presentation Presets

| Preset | Engine & Entry Points | Use Case |
| :--- | :--- | :--- |
| **Preset A — CCBA Executive / Town Hall** | `ccba_ooxml.pptx` (`add_executive_chrome`, `append_ooxml_bullet`, `add_native_chart`, `add_tricolor_slogan`, `crop_browser_screenshot`, `add_browser_showcase_frame`, `add_photo_gallery_grid`) | Annual reports, leadership conferences, strategic briefings (top-left IBST-BIM logo, right-aligned uppercase kicker + red rule, 30pt Navy title, 12 layout archetypes, native editable charts/tables) |
| **Preset B — CCBA Swiss v3.4** | `ccba_ooxml.pptx.DeckBuilder` & `CCBAPresentationTheme` | Fast Markdown-to-PPTX technical summaries (3-color top bar, left eyebrow pill, Slate typography) |

Both presets enforce a **single unified CCBA Brand v3.4 palette** (`#363883` Dark Blue, `#005A9C` WCAG AA Primary UI Blue, `#DA251C` IBST Red, `#0093DD` BIM Bright Blue strictly for graphics & `BETTER`), `Segoe UI` (`Regular / Semibold / Black`) on Windows, and the centered tri-color footer slogan `Smarter · Faster · Better`.

### Official Master PowerPoint Template (`.potx`) & Component Kit

- **Bundled Master Template:** `ccba_ooxml/templates/assets/CCBA_Master_Template_v3.4.potx` — genuine OOXML Slide Master (`CCBA Brand v3.4` Theme Color Scheme + `Segoe UI` Vietnamese Font Scheme + locked IBST-BIM logo/red rule/tri-color footer slogan) with **10 named Slide Layouts** (`CCBALayout.TITLE_COVER` through `CCBALayout.BLANK_CHROME`, including full-bleed `#363883` `SECTION_DIVIDER_DARK`).
- **Dual-use API:** Humans double-click `.potx` (or copy-paste from `build_ccba_component_kit()`); AI scripts call `prs = load_ccba_master_template()` and pass `master_backed=True` to `add_executive_chrome()` so newly added manual slides (`Ctrl+M`) inherit the exact same CCBA chrome and theme.
- **One-line CLI Entry Points (`python -m ccba_ooxml ...`):**
  - `pptx-template -o Templates/` — exports `.potx`, 12-slide Component Kit `.pptx`, 1-click `install_ccba_pptx_template.ps1`, and Vietnamese guide.
  - `source-audit report.docx --target-year 2026` — Phase 1 arithmetic sum & year-consistency pre-audit.
  - `exec-deck deck.yaml -o out.pptx` — declarative YAML-IR executive presentation compiler with automatic Brand v3.4 QA.
  - `pptx-qa out.pptx --export-pngs qa_pngs/` — unified OOXML + geometry + title-wrap + Brand v3.4 gate & COM PNG exporter.
  - `pptx-pdf out.pptx --with-notes` — Presentation PDF or Speaker-Notes read-ahead PDF via PowerPoint COM.

---

## 2. Standard 6-Phase Adaptive Workflow (Path A — Native Windows `ccba_ooxml.pptx`)

1. **Phase 1 — Source Audit & Reference Autopsy (Automatic):**
   - Audit every source table/document (`.docx`/`.xlsx`/`.md`) for arithmetic sums, rounding consistency, year typos, duplicate items, and historical cutoff alignment.
   - Inspect any reference `.pptx` for canvas dimensions, design color tokens, logo asset (`ppt/media/`), and static PNG traps. If reference charts/cards are static PNGs (`0` native charts), **do not** run `unpack/replace.py` — extract the logo/tokens and rebuild natively.
2. **Phase 2 — Adaptive Alignment Gate (3–5 Quick Questions):**
   - Ask 3–5 focused questions covering audience & presentation length, resolution of any source data discrepancies, tone for sensitive/limitation slides, photo/appendix strategy, and Speaker Notes.
   - Skip only if the user explicitly asks to build straight with defaults.
3. **Phase 3 — 06 Mandatory Brand, Security & Governance Guardrails:**
   - **Brand v3.4 & Typography:** Use `Segoe UI` (`Regular / Semibold / Black`) and `add_tricolor_slogan()` for `SMARTER` (`#363883`) · `FASTER` (`#DA251C`) · `BETTER` (`#0093DD`).
   - **Native Charts (`show_value=True`) & OOXML Bullets:** Always use `add_native_chart()` (sets both `plot.has_data_labels = True` and `series.data_labels.show_value = True` so PowerPoint displays bar/column labels) and `append_ooxml_bullet()` (`<a:buChar>`, single `text_frame` per card to prevent vertical overlap).
   - **Zero Blank Photo Boxes on Main Slides:** Keep main presentation slides 100% presentation-ready; place waiting image slots in an optional Appendix `3×2` grid via `add_photo_gallery_grid()`.
   - **Screenshot Hygiene & Zero Credentials:** Strip personal Chrome tabs/bookmarks via `crop_browser_screenshot()` and frame with `add_browser_showcase_frame()`; never embed usernames, passwords, or secrets in slides, scripts, or blueprints.
   - **CCBA Institutional Hierarchy (Auto-active for CCBA/IBST decks):** Advisory phrasing (`tham mưu`) stops strictly at Institute Leadership (`Lãnh đạo Viện`), never directly advising Ministry Leadership.
   - **Safe File Saving:** Always save via `ccba_ooxml.pptx.deck_builder._save_presentation_safe()` to handle OneDrive/PowerPoint file locks gracefully.
4. **Phase 4 — Native Build & Speaker Notes:** Generate native editable charts/tables and concise Speaker Notes per slide.
5. **Phase 5 — Deterministic `ccba_ooxml` QA & Brand Gate:** Run `audit_and_validate_pptx(out_path, check_brand=True)` (unifying `OOXMLValidator` + `extract_text_inventory(issues_only=True)` + `check_brand_compliance` enforcing `RULE-6.1` naming, `Segoe UI` font, WCAG `#0093DD` guard, and zero `#1E3A8A`/`#3B82F6` drift); fix until `report.passed == True` (pass `check_brand=False` only for non-CCBA external decks).
6. **Phase 6 — Visual QA Loop (Windows COM Temp-Copy Export):** Export PNGs via `export_slides_com_safe()` (copies `.pptx` to an isolated temp file so PowerPoint never renders a stale cached version of an open deck), inspect every slide visually for hidden labels, orphan 1-word wraps, or card bottom overflow, and iterate until clean.
