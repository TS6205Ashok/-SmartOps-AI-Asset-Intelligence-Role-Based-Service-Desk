"""
Report Agent â€” generates Excel, CSV, and PDF reports with LLM-written summaries.
"""

import io
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import (
    Font, PatternFill, Alignment, Border, Side, GradientFill
)
from openpyxl.utils import get_column_letter
from openpyxl.chart import BarChart, Reference

from utils.config import settings
from utils.helpers import first_available_df, now_str, series_or_default, score_to_risk_level
from utils.logger import get_logger

logger = get_logger(__name__)

RISK_COLORS = {
    "CRITICAL": "FFEF4444",
    "HIGH": "FFF97316",
    "MEDIUM": "FFEAB308",
    "LOW": "FF22C55E",
}

HEADER_FILL = PatternFill(start_color="FF1E293B", end_color="FF1E293B", fill_type="solid")
HEADER_FONT = Font(color="FFFFFFFF", bold=True, name="Calibri", size=11)
ALT_FILL = PatternFill(start_color="FFF8FAFC", end_color="FFF8FAFC", fill_type="solid")


class ReportAgent:
    """
    Generates multi-format reports from the pipeline state.
    All reports include an LLM-written executive summary.
    """

    def __init__(self):
        self.report_dir = settings.REPORTS_DIR
        self._llm = None

    @property
    def llm(self):
        if self._llm is None:
            self._llm = self._build_llm()
        return self._llm

    def _build_llm(self):
        if settings.using_gemini:
            from langchain_google_genai import ChatGoogleGenerativeAI
            return ChatGoogleGenerativeAI(
                model=settings.LLM_MODEL,
                temperature=0.2,
                google_api_key=settings.GEMINI_API_KEY,
                max_output_tokens=1500,
            )
        elif settings.using_ollama:
            from langchain_community.llms import Ollama
            return Ollama(
                model=settings.OLLAMA_MODEL,
                base_url=settings.OLLAMA_BASE_URL,
                temperature=0.2,
            )
        else:
            logger.warning("No Gemini or Ollama key configured. ReportAgent will use fallbacks.")
            return None

    # â”€â”€ Public API â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

    def generate_all(self, state: Dict[str, Any]) -> Dict[str, str]:
        """
        Generate all report formats.

        Returns:
            dict mapping format name â†’ file path
        """
        df = first_available_df(state, "predictions_df", "features_df", "cleaned_df")
        if df is None or df.empty:
            logger.error("No data available for report generation")
            return {}

        ts = now_str()
        paths: Dict[str, str] = {}

        logger.info(f"ReportAgent: generating reports for {len(df)} assets")

        # CSV export
        try:
            csv_path = self._export_csv(df, ts)
            paths["csv"] = str(csv_path)
        except Exception as e:
            logger.error(f"CSV export failed: {e}")

        # Excel report
        try:
            excel_path = self._export_excel(df, state, ts)
            paths["excel"] = str(excel_path)
        except Exception as e:
            logger.error(f"Excel export failed: {e}")

        # PDF report
        try:
            pdf_path = self._export_pdf(df, state, ts)
            paths["pdf"] = str(pdf_path)
        except Exception as e:
            logger.error(f"PDF export failed: {e}")

        logger.info(f"Reports generated: {list(paths.keys())}")
        return paths

    # â”€â”€ CSV â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

    def _export_csv(self, df: pd.DataFrame, ts: str) -> Path:
        path = self.report_dir / f"asset_intelligence_{ts}.csv"
        df.to_csv(path, index=False)
        logger.info(f"CSV saved: {path}")
        return path

    # â”€â”€ Excel â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

    def _export_excel(self, df: pd.DataFrame, state: Dict, ts: str) -> Path:
        path = self.report_dir / f"asset_intelligence_{ts}.xlsx"
        wb = Workbook()

        # Sheet 1: Executive Summary
        self._build_summary_sheet(wb, df, state)

        # Sheet 2: All Assets
        self._build_assets_sheet(wb, df)

        # Sheet 3: Critical Assets
        self._build_critical_sheet(wb, df)

        # Sheet 4: Browser Research Comparison
        browser_comparison = state.get("browser_comparison", {})
        if browser_comparison:
            self._build_browser_comparison_sheet(wb, browser_comparison)

        # Sheet 5: Recommendations
        self._build_recommendations_sheet(wb, state.get("recommendations", []))

        # Remove default sheet
        if "Sheet" in wb.sheetnames:
            del wb["Sheet"]

        wb.save(path)
        logger.info(f"Excel saved: {path}")
        return path

    def _build_summary_sheet(self, wb: Workbook, df: pd.DataFrame, state: Dict) -> None:
        ws = wb.create_sheet("Executive Summary", 0)
        ws.column_dimensions["A"].width = 30
        ws.column_dimensions["B"].width = 50

        # Title
        ws.merge_cells("A1:B1")
        ws["A1"] = "Service Desk Report"
        ws["A1"].font = Font(name="Calibri", size=16, bold=True, color="FF1E293B")
        ws["A1"].alignment = Alignment(horizontal="center")
        ws.row_dimensions[1].height = 30

        ws["A2"] = f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}"
        ws["A2"].font = Font(italic=True, color="FF64748B")

        # KPIs
        risk_col = "predicted_risk_level" if "predicted_risk_level" in df.columns else "risk_level"
        kpis = [
            ("Total Assets", len(df)),
            ("Critical Risk", int((df.get(risk_col, pd.Series(["LOW"]*len(df))) == "CRITICAL").sum())),
            ("High Risk", int((df.get(risk_col, pd.Series(["LOW"]*len(df))) == "HIGH").sum())),
            ("Services Overdue", int(df.get("overdue_service", pd.Series([0]*len(df))).sum())),
            ("Replacement Needed", int(df.get("replacement_recommended", pd.Series([False]*len(df))).sum())),
            ("Avg Health Score", f"{df.get('health_score', pd.Series([50.0]*len(df))).mean():.1f}/100"),
        ]

        row = 4
        ws.cell(row, 1, "KEY PERFORMANCE INDICATORS").font = Font(bold=True, size=12, color="FF1E293B")
        row += 1
        for label, value in kpis:
            ws.cell(row, 1, label).font = Font(bold=True)
            ws.cell(row, 2, value)
            row += 1

        # LLM Summary
        row += 1
        ws.cell(row, 1, "EXECUTIVE SUMMARY (AI-Generated)").font = Font(bold=True, size=12, color="FF1E293B")
        row += 1
        summary = state.get("llm_fleet_summary", "No AI summary available.")
        ws.merge_cells(f"A{row}:B{row+15}")
        cell = ws.cell(row, 1, summary)
        cell.alignment = Alignment(wrap_text=True, vertical="top")

    def _build_assets_sheet(self, wb: Workbook, df: pd.DataFrame) -> None:
        ws = wb.create_sheet("All Assets")
        display_cols = [c for c in [
            "asset_id", "asset_name", "category", "brand", "model", "location",
            "assigned_to", "asset_age_years", "health_score", "predicted_risk_level",
            "predicted_failure_risk", "days_since_last_service", "overdue_service",
            "replacement_recommended", "predicted_rul_days", "warranty_active",
            "estimated_current_value",
        ] if c in df.columns]

        export_df = df[display_cols].copy()

        # Header row
        for col_idx, col_name in enumerate(display_cols, 1):
            cell = ws.cell(1, col_idx, col_name.replace("_", " ").title())
            cell.font = HEADER_FONT
            cell.fill = HEADER_FILL
            cell.alignment = Alignment(horizontal="center")

        # Data rows
        risk_col_idx = display_cols.index("predicted_risk_level") + 1 if "predicted_risk_level" in display_cols else None

        for row_idx, (_, row) in enumerate(export_df.iterrows(), 2):
            fill = ALT_FILL if row_idx % 2 == 0 else PatternFill(fill_type=None)
            for col_idx, val in enumerate(row, 1):
                cell = ws.cell(row_idx, col_idx, val if pd.notna(val) else "")
                cell.fill = fill

            # Color risk level cell
            if risk_col_idx:
                risk_val = str(row.get("predicted_risk_level" if "predicted_risk_level" in row.index else "risk_level", "LOW"))
                color = RISK_COLORS.get(risk_val, "FF94A3B8")
                ws.cell(row_idx, risk_col_idx).fill = PatternFill(start_color=color, end_color=color, fill_type="solid")
                ws.cell(row_idx, risk_col_idx).font = Font(bold=True, color="FFFFFFFF")

        # Auto-width
        for col_idx in range(1, len(display_cols) + 1):
            ws.column_dimensions[get_column_letter(col_idx)].width = 18

        ws.freeze_panes = "A2"

    def _build_critical_sheet(self, wb: Workbook, df: pd.DataFrame) -> None:
        ws = wb.create_sheet("Critical Assets")
        risk_col = "predicted_risk_level" if "predicted_risk_level" in df.columns else "risk_level"
        critical_df = df[series_or_default(df, risk_col, "LOW").isin(["CRITICAL", "HIGH"])].copy()

        if critical_df.empty:
            ws["A1"] = "No critical or high-risk assets found."
            return

        self._write_df_to_sheet(ws, critical_df.head(50), "Critical & High Risk Assets")

    def _build_recommendations_sheet(self, wb: Workbook, recommendations: List) -> None:
        ws = wb.create_sheet("AI Recommendations")
        if not recommendations:
            ws["A1"] = "No recommendations generated."
            return

        headers = ["Priority", "Category", "Recommendation", "Estimated Impact", "Risk Level"]
        for col_idx, h in enumerate(headers, 1):
            cell = ws.cell(1, col_idx, h)
            cell.font = HEADER_FONT
            cell.fill = HEADER_FILL

        for row_idx, rec in enumerate(recommendations, 2):
            ws.cell(row_idx, 1, rec.get("priority", ""))
            ws.cell(row_idx, 2, rec.get("category", ""))
            cell = ws.cell(row_idx, 3, rec.get("recommendation", ""))
            cell.alignment = Alignment(wrap_text=True)
            ws.cell(row_idx, 4, rec.get("estimated_impact", ""))
            ws.cell(row_idx, 5, rec.get("risk_level", ""))

        ws.column_dimensions["A"].width = 12
        ws.column_dimensions["B"].width = 15
        ws.column_dimensions["C"].width = 60
        ws.column_dimensions["D"].width = 40
        ws.column_dimensions["E"].width = 12

    def _build_browser_comparison_sheet(self, wb: Workbook, browser_comparison: Dict) -> None:
        """Build a sheet showing browser research vs Excel data comparisons."""
        ws = wb.create_sheet("Browser Research Comparison")

        if not browser_comparison:
            ws["A1"] = "No browser research comparison data available."
            return

        row = 1

        # Summary section
        ws.cell(row, 1, "BROWSER RESEARCH SUMMARY").font = Font(bold=True, size=12, color="FF1E293B")
        row += 2

        summary_data = [
            ("Total Assets Analyzed", browser_comparison.get('total_assets', 0)),
            ("Assets with Browser Data", browser_comparison.get('assets_with_browser_data', 0)),
            ("Service Interval Discrepancies", len(browser_comparison.get('service_interval_discrepancies', []))),
            ("Warranty Discrepancies", len(browser_comparison.get('warranty_discrepancies', []))),
            ("Urgent Service Alerts", len(browser_comparison.get('urgent_service_alerts', []))),
            ("Maintenance Recommendations", len(browser_comparison.get('maintenance_recommendations', []))),
        ]

        for label, value in summary_data:
            ws.cell(row, 1, label).font = Font(bold=True)
            ws.cell(row, 2, value)
            row += 1

        row += 2

        # Service Interval Discrepancies
        if browser_comparison.get('service_interval_discrepancies'):
            ws.cell(row, 1, "SERVICE INTERVAL DISCREPANCIES").font = Font(bold=True, size=11, color="FFDC2626")
            row += 1

            headers = ["Asset ID", "Excel Interval (Days)", "Browser Interval (Days)", "Difference", "Recommendation"]
            for col_idx, header in enumerate(headers, 1):
                cell = ws.cell(row, col_idx, header)
                cell.font = HEADER_FONT
                cell.fill = HEADER_FILL
            row += 1

            for discrepancy in browser_comparison['service_interval_discrepancies']:
                ws.cell(row, 1, discrepancy.get('asset_id', ''))
                ws.cell(row, 2, discrepancy.get('excel_interval', ''))
                ws.cell(row, 3, discrepancy.get('browser_interval', ''))
                ws.cell(row, 4, discrepancy.get('difference_days', ''))
                ws.cell(row, 5, discrepancy.get('recommendation', ''))
                row += 1

            row += 2

        # Urgent Service Alerts
        if browser_comparison.get('urgent_service_alerts'):
            ws.cell(row, 1, "URGENT SERVICE ALERTS").font = Font(bold=True, size=11, color="FFEA580C")
            row += 1

            headers = ["Asset ID", "Days Until Service", "Priority", "Recommendation"]
            for col_idx, header in enumerate(headers, 1):
                cell = ws.cell(row, col_idx, header)
                cell.font = HEADER_FONT
                cell.fill = HEADER_FILL
            row += 1

            for alert in browser_comparison['urgent_service_alerts']:
                ws.cell(row, 1, alert.get('asset_id', ''))
                ws.cell(row, 2, alert.get('days_until_service', ''))
                ws.cell(row, 3, alert.get('priority', ''))
                ws.cell(row, 4, alert.get('recommendation', ''))
                row += 1

            row += 2

        # Maintenance Recommendations
        if browser_comparison.get('maintenance_recommendations'):
            ws.cell(row, 1, "MAINTENANCE RECOMMENDATIONS").font = Font(bold=True, size=11, color="FFD97706")
            row += 1

            headers = ["Asset ID", "Priority", "Reason", "Action Required"]
            for col_idx, header in enumerate(headers, 1):
                cell = ws.cell(row, col_idx, header)
                cell.font = HEADER_FONT
                cell.fill = HEADER_FILL
            row += 1

            for rec in browser_comparison['maintenance_recommendations']:
                ws.cell(row, 1, rec.get('asset_id', ''))
                ws.cell(row, 2, rec.get('priority', ''))
                ws.cell(row, 3, rec.get('reason', ''))
                ws.cell(row, 4, rec.get('action_required', ''))
                row += 1

        # Auto-width columns
        for col in range(1, 6):
            ws.column_dimensions[get_column_letter(col)].width = 20

    def _write_df_to_sheet(self, ws, df: pd.DataFrame, title: str = "") -> None:
        """Utility: write a DataFrame to a worksheet with styled headers."""
        if title:
            ws.cell(1, 1, title).font = Font(bold=True, size=12)

        start_row = 2 if title else 1
        cols = list(df.columns)

        for col_idx, col in enumerate(cols, 1):
            cell = ws.cell(start_row, col_idx, col.replace("_", " ").title())
            cell.font = HEADER_FONT
            cell.fill = HEADER_FILL

        for row_idx, (_, row) in enumerate(df.iterrows(), start_row + 1):
            for col_idx, val in enumerate(row, 1):
                ws.cell(row_idx, col_idx, val if pd.notna(val) else "")

    # â”€â”€ PDF â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

    def _export_pdf(self, df: pd.DataFrame, state: Dict, ts: str) -> Path:
        """Generate a professional PDF executive summary using fpdf2."""
        try:
            from fpdf import FPDF
        except ImportError:
            logger.warning("fpdf2 not installed. Skipping PDF generation.")
            return None

        path = self.report_dir / f"asset_intelligence_{ts}.pdf"
        pdf = FPDF()
        pdf.set_auto_page_break(auto=True, margin=15)
        pdf.add_page()

        # Title
        pdf.set_font("Helvetica", "B", 20)
        pdf.set_fill_color(30, 41, 59)
        pdf.set_text_color(255, 255, 255)
        pdf.cell(0, 15, "Service Desk Report", ln=True, align="C", fill=True)

        pdf.set_font("Helvetica", "", 10)
        pdf.set_text_color(100, 116, 139)
        pdf.cell(0, 8, f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')} | Powered by LangGraph AI", ln=True, align="C")
        pdf.ln(5)

        # KPI Summary
        risk_col = "predicted_risk_level" if "predicted_risk_level" in df.columns else "risk_level"
        pdf.set_font("Helvetica", "B", 13)
        pdf.set_text_color(30, 41, 59)
        pdf.cell(0, 10, "Fleet Overview", ln=True)
        pdf.set_font("Helvetica", "", 11)
        pdf.set_text_color(0, 0, 0)

        kpis = [
            f"Total Assets: {len(df)}",
            f"Critical Risk: {int((df.get(risk_col, pd.Series(['LOW']*len(df))) == 'CRITICAL').sum())}",
            f"High Risk: {int((df.get(risk_col, pd.Series(['LOW']*len(df))) == 'HIGH').sum())}",
            f"Services Overdue: {int(df.get('overdue_service', pd.Series([0]*len(df))).sum())}",
            f"Replacement Recommended: {int(df.get('replacement_recommended', pd.Series([False]*len(df))).sum())}",
            f"Avg Health Score: {df.get('health_score', pd.Series([50.0]*len(df))).mean():.1f} / 100",
        ]
        for kpi in kpis:
            pdf.cell(0, 7, f"  â€¢ {kpi}", ln=True)
        pdf.ln(5)

        # Executive Summary
        pdf.set_font("Helvetica", "B", 13)
        pdf.set_text_color(30, 41, 59)
        pdf.cell(0, 10, "Executive Summary (AI-Generated)", ln=True)

        summary = state.get("llm_fleet_summary", "Summary not available.")
        pdf.set_font("Helvetica", "", 10)
        pdf.set_text_color(60, 60, 60)
        # fpdf2 multi_cell handles long text
        try:
            pdf.multi_cell(0, 6, summary)
        except Exception:
            pdf.multi_cell(0, 6, summary.encode("latin-1", "replace").decode("latin-1"))
        pdf.ln(5)

        # Recommendations
        recommendations = state.get("recommendations", [])
        if recommendations:
            pdf.add_page()
            pdf.set_font("Helvetica", "B", 13)
            pdf.set_text_color(30, 41, 59)
            pdf.cell(0, 10, "AI Recommendations", ln=True)
            pdf.set_font("Helvetica", "", 10)
            pdf.set_text_color(60, 60, 60)
            for i, rec in enumerate(recommendations[:7], 1):
                pdf.set_font("Helvetica", "B", 10)
                pdf.cell(0, 7, f"{i}. [{rec.get('priority','')}] {rec.get('category','')}", ln=True)
                pdf.set_font("Helvetica", "", 10)
                try:
                    pdf.multi_cell(0, 6, f"   {rec.get('recommendation','')}")
                except Exception:
                    txt = rec.get("recommendation", "").encode("latin-1", "replace").decode("latin-1")
                    pdf.multi_cell(0, 6, f"   {txt}")
                pdf.ln(2)

        # Critical Assets Table
        risk_col = "predicted_risk_level" if "predicted_risk_level" in df.columns else "risk_level"
        critical_df = df[series_or_default(df, risk_col, "LOW").isin(["CRITICAL", "HIGH"])].head(15)
        if not critical_df.empty:
            pdf.add_page()
            pdf.set_font("Helvetica", "B", 13)
            pdf.set_text_color(30, 41, 59)
            pdf.cell(0, 10, "Critical & High Risk Assets", ln=True)

            table_cols = [c for c in ["asset_id", "asset_name", "category", "brand",
                                        risk_col, "health_score", "days_since_last_service"] if c in critical_df.columns]
            col_widths = [25, 35, 25, 25, 25, 20, 30][:len(table_cols)]

            # Table header
            pdf.set_fill_color(30, 41, 59)
            pdf.set_text_color(255, 255, 255)
            pdf.set_font("Helvetica", "B", 8)
            for col, w in zip(table_cols, col_widths):
                pdf.cell(w, 8, col.replace("_", " ").title()[:15], border=1, fill=True)
            pdf.ln()

            pdf.set_font("Helvetica", "", 8)
            for i, (_, row) in enumerate(critical_df[table_cols].iterrows()):
                if i % 2 == 0:
                    pdf.set_fill_color(248, 250, 252)
                    pdf.set_text_color(0, 0, 0)
                else:
                    pdf.set_fill_color(255, 255, 255)
                    pdf.set_text_color(0, 0, 0)
                for col, w in zip(table_cols, col_widths):
                    val = str(row.get(col, ""))[:15]
                    pdf.cell(w, 7, val, border=1, fill=True)
                pdf.ln()

        # Footer
        pdf.set_font("Helvetica", "I", 8)
        pdf.set_text_color(150, 150, 150)
        pdf.cell(0, 10, "Confidential - Smart Service Desk v1.0 | LangGraph + Gemini", align="C")

        pdf.output(str(path))
        logger.info(f"PDF saved: {path}")
        return path

    def get_excel_bytes(self, state: Dict[str, Any]) -> Optional[bytes]:
        """Return Excel file as bytes for Streamlit download."""
        df = first_available_df(state, "predictions_df", "features_df")
        if df is None:
            return None
        ts = now_str()
        path = self._export_excel(df, state, ts)
        with open(path, "rb") as f:
            return f.read()

    def get_pdf_bytes(self, state: Dict[str, Any]) -> Optional[bytes]:
        """Return PDF file as bytes for Streamlit download."""
        df = first_available_df(state, "predictions_df", "features_df")
        if df is None:
            return None
        ts = now_str()
        path = self._export_pdf(df, state, ts)
        if path and path.exists():
            with open(path, "rb") as f:
                return f.read()
        return None


# â”€â”€ LangGraph node function â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def report_node(state: Dict[str, Any]) -> Dict[str, Any]:
    """LangGraph node: Generate all reports."""
    agent = ReportAgent()
    report_paths = agent.generate_all(state)

    return {
        **state,
        "report_paths": report_paths,
        "status": "reports_complete",
    }


