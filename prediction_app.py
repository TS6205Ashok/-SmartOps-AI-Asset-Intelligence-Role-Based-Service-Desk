"""
Asset Prediction & Maintenance Management System

Run: streamlit run prediction_app.py
"""

import os
os.environ["PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION"] = "python"

import streamlit as st
import pandas as pd
from datetime import datetime
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from graph.workflow import run_pipeline
from utils.config import settings
from utils.logger import get_logger

logger = get_logger(__name__)

# Page config
st.set_page_config(
    page_title="Asset Prediction System",
    page_icon="ðŸ”®",
    layout="wide"
)

from utils.logger import get_logger

logger = get_logger(__name__)

# Custom CSS
st.markdown("""
<style>
.metric-card {
    background: white;
    border-radius: 10px;
    padding: 20px;
    text-align: center;
    box-shadow: 0 2px 4px rgba(0,0,0,0.05);
}

.metric-value { font-size: 2.5em; font-weight: bold; color: #667eea; }
.metric-label { color: #666; font-size: 0.9em; margin-top: 5px; }

.section-header {
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
    color: white;
    padding: 15px;
    border-radius: 10px;
    margin: 20px 0;
    font-weight: bold;
}

.status-high { color: #ff6b6b; }
.status-medium { color: #ffc107; }
.status-low { color: #28a745; }
</style>
""", unsafe_allow_html=True)

def show_home_page():
    st.markdown('<div class="section-header">ðŸ  Welcome to Asset Prediction System</div>', unsafe_allow_html=True)
    st.markdown("""
    **AI-powered asset failure prediction with browser automation and web research.**

    The system uses multiple AI agents that actually open web browsers to search for detailed product service information, maintenance schedules, and technical specifications for each asset in your data.

    ### ðŸš€ How to Use:
    1. **ðŸ“¤ Upload Data** - Upload your Excel/CSV file with asset information
    2. **ðŸ” Analysis Results** - View comprehensive AI analysis and predictions
    3. **ðŸ“‹ Reports** - Download professional Excel/CSV reports
    4. **ðŸ“Š Dashboard** - Monitor system performance and metrics

    ### ðŸ¤– AI Agent Pipeline:
    - ðŸ“¤ **Upload Agent**: Processes and validates your data
    - ðŸ§¹ **Cleaning Agent**: Removes duplicates and fixes data quality
    - ðŸŒ **Research Agent**: Browses web for product service information
    - ðŸŽ¯ **Feature Agent**: Creates ML features from your data
    - ðŸ¤– **Prediction Agent**: Runs XGBoost models for failure prediction
    - ðŸ’­ **Reasoning Agent**: Provides AI-powered explanations
    - ðŸ“Š **Report Agent**: Generates professional reports
    """)

def show_upload_page():
    st.markdown('<div class="section-header">ðŸ“¤ Upload Asset Data</div>', unsafe_allow_html=True)
    st.markdown("Upload an Excel or CSV file containing your asset information. **The AI agents will automatically open web browsers to research each product** - searching for service intervals, maintenance schedules, warranty information, and technical specifications to provide accurate predictions.")

    # File upload
    uploaded_file = st.file_uploader(
        "Choose Excel or CSV file",
        type=["xlsx", "xls", "csv"],
        help="Upload asset data with columns like: asset_id, asset_name, category, brand, purchase_date, etc."
    )

    if uploaded_file:
        try:
            # Load file
            if uploaded_file.name.endswith('.csv'):
                df = pd.read_csv(uploaded_file)
            else:
                df = pd.read_excel(uploaded_file)

            st.session_state.uploaded_df = df

            st.success(f"âœ… File loaded: {len(df)} assets")

            # Data preview
            st.subheader("ðŸ“Š Data Preview")
            st.dataframe(df.head(10), use_container_width=True)

            # Basic stats
            col1, col2, col3, col4 = st.columns(4)
            with col1:
                st.metric("Total Assets", len(df))
            with col2:
                st.metric("Columns", len(df.columns))
            with col3:
                st.metric("Categories", len(df.get('category', pd.Series()).unique()) if 'category' in df.columns else 0)
            with col4:
                st.metric("Brands", len(df.get('brand', pd.Series()).unique()) if 'brand' in df.columns else 0)

            # Run analysis button
            st.divider()
            if st.button("ðŸš€ Start AI Analysis", type="primary", use_container_width=True):
                with st.spinner("ðŸ¤– AI Agents working... This may take several minutes"):
                    try:
                        # Show progress
                        progress_bar = st.progress(0)
                        status_text = st.empty()

                        status_text.text("ðŸ“¤ Upload Agent: Processing file...")
                        progress_bar.progress(10)

                        # Run the full agent pipeline
                        results = run_pipeline(
                            file_input=df,
                            filename=uploaded_file.name,
                            run_research=run_research,
                            run_reporting=run_reporting
                        )

                        status_text.text("âœ… Analysis complete!")
                        progress_bar.progress(100)

                        st.session_state.results = results
                        st.success("âœ… Analysis complete!")

                        # Force refresh to show results
                        st.rerun()

                    except Exception as e:
                        st.error(f"âŒ Analysis failed: {str(e)}")
                        logger.error(f"Pipeline error: {e}", exc_info=True)

        except Exception as e:
            st.error(f"âŒ Error loading file: {str(e)}")

def show_analysis_page():
    if not st.session_state.results:
        st.warning("ðŸ“¤ Please upload data and run analysis first")
        return

    results = st.session_state.results

    # Agent Performance Section
    st.markdown('<div class="section-header">ðŸ¤– Agent Performance Results</div>', unsafe_allow_html=True)

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        if 'raw_df' in results:
            st.metric("ðŸ“¤ Upload Agent", f"{len(results['raw_df'])} assets loaded")
        else:
            st.metric("ðŸ“¤ Upload Agent", "Completed")
    with col2:
        if 'cleaned_df' in results:
            st.metric("ðŸ§¹ Cleaning Agent", f"{len(results['cleaned_df'])} assets cleaned")
        else:
            st.metric("ðŸ§¹ Cleaning Agent", "Completed")
    with col3:
        if 'features_df' in results:
            st.metric("ðŸŽ¯ Feature Agent", f"{len(results['features_df'])} features engineered")
        else:
            st.metric("ðŸŽ¯ Feature Agent", "Completed")
    with col4:
        if 'web_research' in results and results['web_research']:
            st.metric("ðŸŒ Research Agent", f"{len(results['web_research'])} products researched")
        else:
            st.metric("ðŸŒ Research Agent", "No research" if not run_research else "Completed")

    # Show agent details
    with st.expander("View Agent Execution Details"):
        if 'cleaning_report' in results:
            st.subheader("ðŸ§¹ Data Cleaning Report")
            st.json(results['cleaning_report'])

        if 'feature_report' in results:
            st.subheader("ðŸŽ¯ Feature Engineering Report")
            st.json(results['feature_report'])

        if 'merge_report' in results:
            st.subheader("ðŸ”— Data Merge Report")
            st.json(results['merge_report'])

    # ML Model Results Section
    st.markdown('<div class="section-header">ðŸ¤– Machine Learning Model Results</div>', unsafe_allow_html=True)

    if 'predictions_df' in results and results['predictions_df'] is not None:
        pred_df = results['predictions_df']

        # ML Performance Metrics
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("ðŸŽ¯ Total Predictions", len(pred_df))
        with col2:
            if 'model_metrics' in results and results['model_metrics']:
                accuracy = results['model_metrics'].get('accuracy', 0)
                st.metric("ðŸ“Š Model Accuracy", f"{accuracy:.3f}")
            else:
                st.metric("ðŸ“Š Model Accuracy", "N/A")
        with col3:
            high_risk = len(pred_df[pred_df.get('predicted_risk_level', '').str.upper().isin(['HIGH', 'CRITICAL'])])
            st.metric("âš ï¸ High Risk Assets", high_risk)
        with col4:
            avg_health = pred_df.get('health_score', pd.Series()).mean()
            st.metric("ðŸ’š Avg Health Score", f"{avg_health:.2f}" if not pd.isna(avg_health) else "N/A")

        # Model Details
        with st.expander("View ML Model Details"):
            if 'model_metrics' in results and results['model_metrics']:
                st.subheader("ðŸ“Š Model Performance Metrics")
                metrics = results['model_metrics']
                col1, col2, col3, col4 = st.columns(4)
                with col1:
                    st.metric("Accuracy", f"{metrics.get('accuracy', 0):.3f}")
                with col2:
                    st.metric("Precision", f"{metrics.get('precision', 0):.3f}")
                with col3:
                    st.metric("Recall", f"{metrics.get('recall', 0):.3f}")
                with col4:
                    st.metric("F1-Score", f"{metrics.get('f1_score', 0):.3f}")

            if 'feature_importance' in results and results['feature_importance']:
                st.subheader("ðŸŽ¯ Feature Importance")
                importance = results['feature_importance']
                if isinstance(importance, dict):
                    imp_df = pd.DataFrame(list(importance.items()), columns=['Feature', 'Importance'])
                    imp_df = imp_df.sort_values('Importance', ascending=False).head(10)
                    st.bar_chart(imp_df.set_index('Feature'))

    # Summary metrics
    st.markdown('<div class="section-header">ðŸ“ˆ Analysis Summary</div>', unsafe_allow_html=True)

    if 'predictions_df' in results and results['predictions_df'] is not None:
        pred_df = results['predictions_df']

        # Risk distribution
        risk_counts = pred_df.get('predicted_risk_level', pd.Series()).value_counts()
        total = len(pred_df)

        col1, col2, col3, col4, col5 = st.columns(5)
        with col1:
            st.metric("Total Assets", total)
        with col2:
            high = len(pred_df[pred_df.get('predicted_risk_level', '').str.upper().isin(['HIGH', 'CRITICAL'])])
            st.metric("High Risk", high, f"{high/total*100:.1f}%" if total > 0 else "0%")
        with col3:
            med = len(pred_df[pred_df.get('predicted_risk_level', '').str.upper().isin(['MEDIUM'])])
            st.metric("Medium Risk", med, f"{med/total*100:.1f}%" if total > 0 else "0%")
        with col4:
            low = len(pred_df[pred_df.get('predicted_risk_level', '').str.upper().isin(['LOW'])])
            st.metric("Low Risk", low, f"{low/total*100:.1f}%" if total > 0 else "0%")
        with col5:
            avg_health = pred_df.get('health_score', pd.Series()).mean()
            st.metric("Avg Health Score", f"{avg_health:.2f}" if not pd.isna(avg_health) else "N/A")

    # Predictions table
    st.markdown('<div class="section-header">ðŸ” Detailed Predictions</div>', unsafe_allow_html=True)
    if 'predictions_df' in results and results['predictions_df'] is not None:
        pred_df = results['predictions_df']

        # Filters
        col1, col2 = st.columns(2)
        with col1:
            risk_filter = st.multiselect(
                "Filter by Risk Level",
                options=['Low', 'Medium', 'High', 'Critical'],
                default=['High', 'Critical'] if len(pred_df) > 0 else []
            )
        with col2:
            sort_by = st.selectbox("Sort by", ['health_score', 'predicted_failure_risk', 'asset_name'],
                                 index=0 if 'health_score' in pred_df.columns else 2)

        # Apply filters
        filtered_df = pred_df
        if risk_filter and 'predicted_risk_level' in pred_df.columns:
            filtered_df = pred_df[pred_df['predicted_risk_level'].str.upper().isin([r.upper() for r in risk_filter])]

        # Sort
        if sort_by in filtered_df.columns:
            ascending = sort_by != 'predicted_failure_risk'
            filtered_df = filtered_df.sort_values(sort_by, ascending=ascending)

        # Color coding for risk levels
        def color_risk(val):
            if str(val).upper() == 'CRITICAL':
                return 'background-color: #ffebee; color: #c62828; font-weight: bold'
            elif str(val).upper() == 'HIGH':
                return 'background-color: #fff3e0; color: #ef6c00; font-weight: bold'
            elif str(val).upper() == 'MEDIUM':
                return 'background-color: #fffde7; color: #f57f17'
            elif str(val).upper() == 'LOW':
                return 'background-color: #e8f5e8; color: #2e7d32'
            return ''

        # Display with styling
        styled_df = filtered_df.style.applymap(color_risk, subset=['predicted_risk_level'] if 'predicted_risk_level' in filtered_df.columns else [])

        # Show key columns first
        key_columns = ['asset_id', 'asset_name', 'predicted_risk_level', 'health_score', 'replacement_recommended', 'predicted_rul_days']
        available_key_cols = [col for col in key_columns if col in filtered_df.columns]

        st.subheader("ðŸŽ¯ Key ML Predictions")
        st.dataframe(filtered_df[available_key_cols].style.applymap(color_risk, subset=['predicted_risk_level'] if 'predicted_risk_level' in filtered_df.columns else []),
                   use_container_width=True)

        st.subheader("ðŸ“Š Complete Prediction Details")
        st.dataframe(styled_df, use_container_width=True)

        # Export predictions
        csv = filtered_df.to_csv(index=False)
        st.download_button(
            "ðŸ“¥ Download Predictions CSV",
            csv,
            "predictions.csv",
            "text/csv",
            key='download-predictions'
        )

    # AI Insights
    st.markdown('<div class="section-header">ðŸ¤– AI Insights & Recommendations</div>', unsafe_allow_html=True)

    col1, col2 = st.columns(2)

    with col1:
        if 'llm_fleet_summary' in results and results['llm_fleet_summary']:
            st.subheader("ðŸ“Š Fleet Summary")
            st.write(results['llm_fleet_summary'])
        else:
            st.subheader("ðŸ“Š Fleet Summary")
            st.info("LLM analysis not available. Using fallback analysis.")
            # Generate basic summary
            if 'predictions_df' in results and results['predictions_df'] is not None:
                pred_df = results['predictions_df']
                total = len(pred_df)
                high_risk = len(pred_df[pred_df.get('predicted_risk_level', '').str.upper().isin(['HIGH', 'CRITICAL'])])
                st.write(f"Analysis of {total} assets completed. {high_risk} assets identified as high risk requiring immediate attention.")

        if 'llm_patterns' in results and results['llm_patterns']:
            st.subheader("ðŸ” Detected Patterns")
            st.write(results['llm_patterns'])
        else:
            st.subheader("ðŸ” Detected Patterns")
            st.info("Pattern analysis not available. Using basic analysis.")
            # Show basic patterns
            if 'predictions_df' in results and results['predictions_df'] is not None:
                pred_df = results['predictions_df']
                brand_risks = pred_df.groupby('brand')['predicted_risk_level'].value_counts().unstack().fillna(0)
                st.write("Risk distribution by brand:")
                st.dataframe(brand_risks)

    with col2:
        if 'recommendations' in results and results['recommendations']:
            st.subheader("ðŸ’¡ AI Recommendations")
            for i, rec in enumerate(results['recommendations'][:10], 1):  # Limit to 10
                if isinstance(rec, dict):
                    priority = rec.get('priority', 'Normal')
                    text = rec.get('text', str(rec))
                    if priority.upper() == 'HIGH':
                        st.error(f"{i}. **{priority}**: {text}")
                    elif priority.upper() == 'MEDIUM':
                        st.warning(f"{i}. **{priority}**: {text}")
                    else:
                        st.info(f"{i}. **{priority}**: {text}")
                else:
                    st.info(f"{i}. {rec}")
        else:
            st.subheader("ðŸ’¡ Basic Recommendations")
            st.info("AI recommendations not available. Using rule-based suggestions.")
            # Generate basic recommendations
            if 'predictions_df' in results and results['predictions_df'] is not None:
                pred_df = results['predictions_df']
                high_risk = pred_df[pred_df.get('predicted_risk_level', '').str.upper().isin(['HIGH', 'CRITICAL'])]
                if len(high_risk) > 0:
                    st.error(f"1. **HIGH**: Schedule immediate maintenance for {len(high_risk)} high-risk assets")
                st.info("2. **MEDIUM**: Review service schedules for all assets")
                st.info("3. **LOW**: Implement preventive maintenance program")

        if 'asset_explanations' in results and results['asset_explanations']:
            st.subheader("âš ï¸ Critical Asset Explanations")
            for asset_id, explanation in list(results['asset_explanations'].items())[:5]:  # Limit to 5
                with st.expander(f"Asset {asset_id}"):
                    st.write(explanation)
        else:
            st.subheader("âš ï¸ Critical Assets")
            st.info("Detailed explanations not available. Showing high-risk assets.")
            # Show basic high-risk assets
            if 'predictions_df' in results and results['predictions_df'] is not None:
                pred_df = results['predictions_df']
                high_risk = pred_df[pred_df.get('predicted_risk_level', '').str.upper().isin(['HIGH', 'CRITICAL'])]
                if len(high_risk) > 0:
                    for _, row in high_risk.head(3).iterrows():
                        st.warning(f"**{row.get('asset_id', 'N/A')}** ({row.get('asset_name', 'N/A')}): High risk - requires immediate attention")
                else:
                    st.success("No critical assets identified")

def show_reports_page():
    if not st.session_state.results or 'report_paths' not in st.session_state.results:
        st.warning("ðŸ“¤ Please upload data and run analysis to generate reports")
        return

    st.markdown('<div class="section-header">ðŸ“„ Generated Reports</div>', unsafe_allow_html=True)

    report_paths = st.session_state.results['report_paths']

    col1, col2, col3 = st.columns(3)

    if 'excel' in report_paths and os.path.exists(report_paths['excel']):
        with col1:
            with open(report_paths['excel'], 'rb') as f:
                st.download_button(
                    "ðŸ“Š Download Excel Report",
                    f,
                    file_name=f"asset_analysis_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                )

    if 'csv' in report_paths and os.path.exists(report_paths['csv']):
        with col2:
            with open(report_paths['csv'], 'rb') as f:
                st.download_button(
                    "ðŸ“„ Download CSV Report",
                    f,
                    file_name=f"asset_analysis_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
                    mime="text/csv"
                )

    if 'pdf' in report_paths and os.path.exists(report_paths['pdf']):
        with col3:
            with open(report_paths['pdf'], 'rb') as f:
                st.download_button(
                    "ðŸ“• Download PDF Report",
                    f,
                    file_name=f"asset_analysis_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf",
                    mime="application/pdf"
                )

    # Model metrics
    if 'model_metrics' in st.session_state.results:
        st.subheader("ðŸ“Š Model Performance")
        metrics = st.session_state.results['model_metrics']
        if metrics:
            col1, col2, col3, col4 = st.columns(4)
            with col1:
                st.metric("Accuracy", f"{metrics.get('accuracy', 0):.3f}")
            with col2:
                st.metric("Precision", f"{metrics.get('precision', 0):.3f}")
            with col3:
                st.metric("Recall", f"{metrics.get('recall', 0):.3f}")
            with col4:
                st.metric("F1-Score", f"{metrics.get('f1_score', 0):.3f}")

    # Feature importance
    if 'feature_importance' in st.session_state.results:
        st.subheader("ðŸŽ¯ Feature Importance")
        importance = st.session_state.results['feature_importance']
        if importance:
            # Convert to DataFrame for display
            if isinstance(importance, dict):
                imp_df = pd.DataFrame(list(importance.items()), columns=['Feature', 'Importance'])
                imp_df = imp_df.sort_values('Importance', ascending=False).head(10)
                st.bar_chart(imp_df.set_index('Feature'))

def show_dashboard_page():
    st.markdown('<div class="section-header">ðŸ“Š System Dashboard</div>', unsafe_allow_html=True)

    # System status
    col1, col2, col3, col4 = st.columns(4)

    with col1:
        if settings.using_gemini:
            st.success("ðŸ¤– Gemini AI: Connected")
        elif settings.using_ollama:
            st.success("ðŸ¦™ Ollama: Connected")
        else:
            st.error("âŒ No LLM available")

    with col2:
        if run_research:
            st.success("ðŸŒ Browser Research: Enabled")
        else:
            st.warning("ðŸŒ Browser Research: Disabled")

    with col3:
        if st.session_state.results:
            st.success("ðŸ“Š Analysis: Complete")
        else:
            st.info("ðŸ“Š Analysis: Pending")

    with col4:
        if st.session_state.uploaded_df is not None:
            st.metric("ðŸ“ Data Loaded", f"{len(st.session_state.uploaded_df)} assets")
        else:
            st.metric("ðŸ“ Data Loaded", "0 assets")

    # Agent pipeline status
    st.subheader("ðŸ¤– Agent Pipeline Status")
    agents = [
        ("ðŸ“¤ Upload Agent", "Processes and validates input data"),
        ("ðŸ§¹ Cleaning Agent", "Removes duplicates and fixes data quality"),
        ("ðŸŒ Research Agent", "Browses web for product service information"),
        ("ðŸ”— Merge Agent", "Combines research data with original data"),
        ("ðŸŽ¯ Feature Agent", "Creates ML features from processed data"),
        ("ðŸ¤– Prediction Agent", "Runs XGBoost models for failure prediction"),
        ("ðŸ’­ Reasoning Agent", "Provides AI-powered explanations"),
        ("ðŸ“Š Report Agent", "Generates Excel/CSV reports")
    ]

    for agent_name, description in agents:
        col1, col2 = st.columns([1, 3])
        with col1:
            if st.session_state.results:
                st.success(f"{agent_name}: âœ… Complete")
            else:
                st.info(f"{agent_name}: â³ Waiting")
        with col2:
            st.caption(description)

    # Recent activity
    st.subheader("ðŸ“‹ Recent Activity")
    if st.session_state.results and 'status' in st.session_state.results:
        st.success(f"âœ… Pipeline completed: {st.session_state.results['status']}")
        if 'report_paths' in st.session_state.results:
            reports = st.session_state.results['report_paths']
            st.info(f"ðŸ“„ Reports generated: {len([r for r in reports.values() if os.path.exists(r)])} files")
    else:
        st.info("No recent activity")

def main():
    st.title("ðŸ”® Asset Prediction & Maintenance Management System")
    st.markdown("**AI-powered asset failure prediction with browser automation and web research.** The system uses multiple AI agents that actually open web browsers to search for detailed product service information, maintenance schedules, and technical specifications for each asset in your data.")

    # Check API keys
    if not settings.active_llm_key:
        st.error("âŒ No LLM API key configured. Please set GEMINI_API_KEY in .env file.")
        return

    # Initialize session state
    if "results" not in st.session_state:
        st.session_state.results = None
    if "uploaded_df" not in st.session_state:
        st.session_state.uploaded_df = None
    if "current_page" not in st.session_state:
        st.session_state.current_page = "home"

    # Sidebar
    with st.sidebar:
        st.header("âš™ï¸ Configuration")
        run_research = st.checkbox("Enable Web Research", value=True,
                                 help="AI agents will open real browsers to search for product service information, maintenance schedules, and technical specs")
        run_reporting = st.checkbox("Generate Reports", value=True,
                                  help="Create Excel, CSV, and PDF reports")

        st.divider()
        st.header("ðŸ¤– AI Agent Pipeline")
        st.markdown("""
        **Agent Workflow:**
        1. ðŸ“¤ **Upload Agent**: Validates Excel data
        2. ðŸ§¹ **Cleaning Agent**: Fixes data quality issues
        3. ðŸŒ **Research Agent**: Browses web for service info
        4. ðŸ”— **Merge Agent**: Combines data with research
        5. ðŸŽ¯ **Feature Agent**: Creates ML features
        6. ðŸ¤– **Prediction Agent**: Runs failure predictions
        7. ðŸ’­ **Reasoning Agent**: Explains results with AI
        8. ðŸ“Š **Report Agent**: Generates professional reports
        """)

        st.divider()
        st.header("ðŸ“Š System Status")
        if settings.using_gemini:
            st.success("ðŸ¤– Gemini AI: Connected")
        elif settings.using_ollama:
            st.success("ðŸ¦™ Ollama: Connected")
        else:
            st.error("âŒ No LLM available")

        if run_research:
            st.success("ðŸŒ Browser Research: Enabled")
        else:
            st.warning("ðŸŒ Browser Research: Disabled")

    # Navigation buttons
    st.markdown("---")
    col1, col2, col3, col4 = st.columns(4)

    with col1:
        if st.button("ðŸ“¤ Upload Data", use_container_width=True, type="secondary"):
            st.session_state.current_page = "upload"

    with col2:
        if st.button("ðŸ” Analysis Results", use_container_width=True, type="secondary"):
            st.session_state.current_page = "analysis"

    with col3:
        if st.button("ðŸ“‹ Reports", use_container_width=True, type="secondary"):
            st.session_state.current_page = "reports"

    with col4:
        if st.button("ðŸ“Š Dashboard", use_container_width=True, type="secondary"):
            st.session_state.current_page = "dashboard"

    st.markdown("---")

    # Page routing
    if st.session_state.current_page == "upload":
        show_upload_page()
    elif st.session_state.current_page == "analysis":
        show_analysis_page()
    elif st.session_state.current_page == "reports":
        show_reports_page()
    elif st.session_state.current_page == "dashboard":
        show_dashboard_page()
    else:
        show_home_page()

    # Footer
    st.divider()
    st.caption("ðŸ”® Asset Prediction System - Powered by AI Agents & Machine Learning")

if __name__ == "__main__":
    main()
