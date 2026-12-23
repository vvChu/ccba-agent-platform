"""CCBA OOXML Utilities.

Shared library for packaging, unpackaging, validating, formatting, and DOM manipulating docx/pptx/xlsx documents.
Root exports expose the 22-symbol Core Kernel (`__all__` / `_LAZY_EXPORTS`); legacy domain
symbols remain temporarily accessible via `_DEPRECATED_SHIMS` (sunset 2027-06-30) and emit
`DeprecationWarning` pointing callers to `ccba_ooxml.{docx,pptx,xlsx,form_filler,calc,converter,tables}`.
"""

from __future__ import annotations

import importlib
import warnings
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .calc import audit_xlsx_formula_errors as audit_xlsx_formula_errors
    from .calc import recalc_xlsx as recalc_xlsx
    from .calc import setup_libreoffice_macro as setup_libreoffice_macro
    from .converter import convert_to_pdf as convert_to_pdf
    from .converter import docx_to_pdf as docx_to_pdf
    from .converter import xlsx_to_pdf as xlsx_to_pdf
    from .docx import (
        CCBADocxTheme as CCBADocxTheme,
    )
    from .docx import (
        CommentEngine as CommentEngine,
    )
    from .docx import (
        Document as Document,
    )
    from .docx import (
        DocxDocument,
        TechnicalReportBuilder,
        build_tech_report_from_yaml,
    )
    from .docx import (
        DocxXMLEditor as DocxXMLEditor,
    )
    from .docx import (
        XMLEditor as XMLEditor,
    )
    from .docx import (
        clone_xml_text as clone_xml_text,
    )
    from .docx import (
        get_authors_from_docx as get_authors_from_docx,
    )
    from .docx import (
        get_tracked_change_authors as get_tracked_change_authors,
    )
    from .docx import (
        infer_author as infer_author,
    )
    from .docx import (
        merge_runs as merge_runs,
    )
    from .docx import (
        revert_deletion as revert_deletion,
    )
    from .docx import (
        revert_insertion as revert_insertion,
    )
    from .docx import (
        simplify_redlines as simplify_redlines,
    )
    from .docx import (
        suggest_deletion as suggest_deletion,
    )
    from .docx import (
        suggest_paragraph as suggest_paragraph,
    )
    from .form_filler import (
        BaseFormFillerEngine as BaseFormFillerEngine,
    )
    from .form_filler import (
        EngineUnavailableError as EngineUnavailableError,
    )
    from .form_filler import (
        FormFillConfig as FormFillConfig,
    )
    from .form_filler import (
        FormFillerError as FormFillerError,
    )
    from .form_filler import (
        FormLayoutGuard as FormLayoutGuard,
    )
    from .form_filler import (
        LayoutGuardError as LayoutGuardError,
    )
    from .form_filler import (
        SofficeFallbackEngine as SofficeFallbackEngine,
    )
    from .form_filler import (
        TableRule as TableRule,
    )
    from .form_filler import (
        TemplateNotFoundError as TemplateNotFoundError,
    )
    from .form_filler import (
        TemplateProtectionError as TemplateProtectionError,
    )
    from .form_filler import (
        WinwordEngine as WinwordEngine,
    )
    from .form_filler import (
        WordFormFiller,
    )
    from .format import FormattingProfile as FormattingProfile
    from .format import convert_md_to_docx, format_docx
    from .pack import pack_document, validate_document
    from .pptx import (
        CardItem as CardItem,
    )
    from .pptx import (
        CCBAPresentationTheme as CCBAPresentationTheme,
    )
    from .pptx import (
        DeckBuilder,
    )
    from .pptx import (
        MarkdownDeckParser as MarkdownDeckParser,
    )
    from .pptx import (
        ParagraphData as ParagraphData,
    )
    from .pptx import (
        PresentationInventory as PresentationInventory,
    )
    from .pptx import (
        ShapeData as ShapeData,
    )
    from .pptx import (
        SlideSpec as SlideSpec,
    )
    from .pptx import (
        SlideType as SlideType,
    )
    from .pptx import (
        apply_replacements as apply_replacements,
    )
    from .pptx import (
        build_presentation_from_markdown as build_presentation_from_markdown,
    )
    from .pptx import (
        extract_text_inventory as extract_text_inventory,
    )
    from .pptx import (
        generate_thumbnails as generate_thumbnails,
    )
    from .pptx import (
        get_inventory_as_dict as get_inventory_as_dict,
    )
    from .pptx import (
        pptx_inventory as pptx_inventory,
    )
    from .pptx import (
        pptx_replace_text as pptx_replace_text,
    )
    from .pptx import (
        rearrange_presentation as rearrange_presentation,
    )
    from .pptx import (
        rearrange_slides as rearrange_slides,
    )
    from .pptx import (
        save_inventory as save_inventory,
    )
    from .soffice import find_soffice_bin, get_soffice_env, run_soffice
    from .tables import (
        StructuredTable as StructuredTable,
    )
    from .tables import (
        TableReconstructor as TableReconstructor,
    )
    from .tables import (
        make_descriptive_table_slug as make_descriptive_table_slug,
    )
    from .tables import (
        vietnamese_to_ascii as vietnamese_to_ascii,
    )
    from .unpack import unpack_document
    from .workspace import OOXMLWorkspace
    from .xlsx import (
        CalculationSheetBuilder,
        XlsxHeaderStyle,
        XlsxMediaLimitError,
        XlsxReader,
        XlsxTemplateFiller,
        XlsxWorkbookWriter,
        build_calc_sheet_from_yaml,
        sanitize_xlsx_value,
    )
    from .xlsx import (
        CCBAExcelTheme as CCBAExcelTheme,
    )
    from .xlsx import (
        MergedCellWriteError as MergedCellWriteError,
    )
    from .xlsx import (
        XlsxFillConfig as XlsxFillConfig,
    )
    from .xlsx import (
        resolve_formula as resolve_formula,
    )

_DEPRECATION_SUNSET = "2027-06-30"

__all__ = [
    # Core document packaging & workspace
    "pack_document",
    "unpack_document",
    "validate_document",
    "OOXMLWorkspace",
    # Core DOCX formatting & markdown conversion
    "format_docx",
    "convert_md_to_docx",
    # Core LibreOffice runner
    "run_soffice",
    "find_soffice_bin",
    "get_soffice_env",
    # Flagship domain facade classes & Honest-Floor Spoke/contract seams
    "DocxDocument",
    "TechnicalReportBuilder",
    "build_tech_report_from_yaml",
    "DeckBuilder",
    "WordFormFiller",
    "XlsxTemplateFiller",
    "XlsxWorkbookWriter",
    "XlsxReader",
    "XlsxHeaderStyle",
    "sanitize_xlsx_value",
    "XlsxMediaLimitError",
    "CalculationSheetBuilder",
    "build_calc_sheet_from_yaml",
]

# Unannotated ast.Assign so check_init_lazy_exports_parity inspects all keys.
_LAZY_EXPORTS = {
    "pack_document": "ccba_ooxml.pack",
    "unpack_document": "ccba_ooxml.unpack",
    "validate_document": "ccba_ooxml.pack",
    "OOXMLWorkspace": "ccba_ooxml.workspace",
    "format_docx": "ccba_ooxml.format",
    "convert_md_to_docx": "ccba_ooxml.format",
    "run_soffice": "ccba_ooxml.soffice",
    "find_soffice_bin": "ccba_ooxml.soffice",
    "get_soffice_env": "ccba_ooxml.soffice",
    "DocxDocument": "ccba_ooxml.docx",
    "TechnicalReportBuilder": "ccba_ooxml.docx",
    "build_tech_report_from_yaml": "ccba_ooxml.docx",
    "DeckBuilder": "ccba_ooxml.pptx",
    "WordFormFiller": "ccba_ooxml.form_filler",
    "XlsxTemplateFiller": "ccba_ooxml.xlsx",
    "XlsxWorkbookWriter": "ccba_ooxml.xlsx",
    "XlsxReader": "ccba_ooxml.xlsx",
    "XlsxHeaderStyle": "ccba_ooxml.xlsx",
    "sanitize_xlsx_value": "ccba_ooxml.xlsx",
    "XlsxMediaLimitError": "ccba_ooxml.xlsx",
    "CalculationSheetBuilder": "ccba_ooxml.xlsx",
    "build_calc_sheet_from_yaml": "ccba_ooxml.xlsx",
}

# Deprecated root re-exports (sunset 2027-06-30); import directly from facade submodules.
_DEPRECATED_SHIMS = {
    "audit_xlsx_formula_errors": "ccba_ooxml.calc",
    "recalc_xlsx": "ccba_ooxml.calc",
    "setup_libreoffice_macro": "ccba_ooxml.calc",
    "convert_to_pdf": "ccba_ooxml.converter",
    "docx_to_pdf": "ccba_ooxml.converter",
    "xlsx_to_pdf": "ccba_ooxml.converter",
    "CCBADocxTheme": "ccba_ooxml.docx",
    "CommentEngine": "ccba_ooxml.docx",
    "Document": "ccba_ooxml.docx",
    "DocxXMLEditor": "ccba_ooxml.docx",
    "XMLEditor": "ccba_ooxml.docx",
    "clone_xml_text": "ccba_ooxml.docx",
    "get_authors_from_docx": "ccba_ooxml.docx",
    "get_tracked_change_authors": "ccba_ooxml.docx",
    "infer_author": "ccba_ooxml.docx",
    "merge_runs": "ccba_ooxml.docx",
    "revert_deletion": "ccba_ooxml.docx",
    "revert_insertion": "ccba_ooxml.docx",
    "simplify_redlines": "ccba_ooxml.docx",
    "suggest_deletion": "ccba_ooxml.docx",
    "suggest_paragraph": "ccba_ooxml.docx",
    "BaseFormFillerEngine": "ccba_ooxml.form_filler",
    "EngineUnavailableError": "ccba_ooxml.form_filler",
    "FormFillConfig": "ccba_ooxml.form_filler",
    "FormFillerError": "ccba_ooxml.form_filler",
    "FormLayoutGuard": "ccba_ooxml.form_filler",
    "LayoutGuardError": "ccba_ooxml.form_filler",
    "SofficeFallbackEngine": "ccba_ooxml.form_filler",
    "TableRule": "ccba_ooxml.form_filler",
    "TemplateNotFoundError": "ccba_ooxml.form_filler",
    "TemplateProtectionError": "ccba_ooxml.form_filler",
    "WinwordEngine": "ccba_ooxml.form_filler",
    "FormattingProfile": "ccba_ooxml.format",
    "CardItem": "ccba_ooxml.pptx",
    "CCBAPresentationTheme": "ccba_ooxml.pptx",
    "MarkdownDeckParser": "ccba_ooxml.pptx",
    "ParagraphData": "ccba_ooxml.pptx",
    "PresentationInventory": "ccba_ooxml.pptx",
    "ShapeData": "ccba_ooxml.pptx",
    "SlideSpec": "ccba_ooxml.pptx",
    "SlideType": "ccba_ooxml.pptx",
    "apply_replacements": "ccba_ooxml.pptx",
    "build_presentation_from_markdown": "ccba_ooxml.pptx",
    "extract_text_inventory": "ccba_ooxml.pptx",
    "generate_thumbnails": "ccba_ooxml.pptx",
    "get_inventory_as_dict": "ccba_ooxml.pptx",
    "pptx_inventory": "ccba_ooxml.pptx",
    "pptx_replace_text": "ccba_ooxml.pptx",
    "rearrange_presentation": "ccba_ooxml.pptx",
    "rearrange_slides": "ccba_ooxml.pptx",
    "save_inventory": "ccba_ooxml.pptx",
    "StructuredTable": "ccba_ooxml.tables",
    "TableReconstructor": "ccba_ooxml.tables",
    "make_descriptive_table_slug": "ccba_ooxml.tables",
    "vietnamese_to_ascii": "ccba_ooxml.tables",
    "MergedCellWriteError": "ccba_ooxml.xlsx",
    "XlsxFillConfig": "ccba_ooxml.xlsx",
    "CCBAExcelTheme": "ccba_ooxml.xlsx",
    "resolve_formula": "ccba_ooxml.xlsx",
}


def __getattr__(name: str) -> Any:
    """Lazy import Core Kernel attributes and warn on deprecated root shims per PEP 562."""
    module_name = _LAZY_EXPORTS.get(name)
    if module_name is not None:
        mod = importlib.import_module(module_name)
        value = getattr(mod, name)
        globals()[name] = value
        return value
    shim_module = _DEPRECATED_SHIMS.get(name)
    if shim_module is not None:
        warnings.warn(
            f"Importing '{name}' from 'ccba_ooxml' is deprecated and will be removed after "
            f"{_DEPRECATION_SUNSET}; import from '{shim_module}' instead.",
            DeprecationWarning,
            stacklevel=2,
        )
        mod = importlib.import_module(shim_module)
        value = getattr(mod, name)
        globals()[name] = value
        return value
    raise AttributeError(f"module '{__name__}' has no attribute '{name}'")


def __dir__() -> list[str]:
    """Expose Core Kernel and deprecated shim attributes to introspection per PEP 562."""
    return sorted(set(globals().keys()) | set(__all__) | set(_DEPRECATED_SHIMS.keys()))
