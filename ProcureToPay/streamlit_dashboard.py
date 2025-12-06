import streamlit as st
import requests
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime, timedelta
import json

# Page config
st.set_page_config(
    page_title="P2P Exception Management",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)

# API Configuration
API_BASE_URL = "http://localhost:8000"
MAX_FEEDBACK_ATTEMPTS = 3

# Custom CSS
st.markdown("""
<style>
    .main-header {
        font-size: 2.5rem;
        font-weight: bold;
        color: #1f77b4;
        margin-bottom: 1rem;
    }
    .metric-card {
        background-color: #f0f2f6;
        padding: 1rem;
        border-radius: 0.5rem;
        margin: 0.5rem 0;
    }
    .severity-high {
        color: #ff4b4b;
        font-weight: bold;
    }
    .severity-medium {
        color: #ffa500;
        font-weight: bold;
    }
    .severity-low {
        color: #00cc00;
        font-weight: bold;
    }
</style>
""", unsafe_allow_html=True)

# Initialize session state
if 'session_id' not in st.session_state:
    st.session_state.session_id = None
if 'analysis_result' not in st.session_state:
    st.session_state.analysis_result = None
if 'feedback_history' not in st.session_state:
    st.session_state.feedback_history = []


def check_api_health():
    """Check if API is running"""
    try:
        response = requests.get(f"{API_BASE_URL}/api/health", timeout=2)
        return response.status_code == 200
    except:
        return False


def fetch_dashboard_metrics():
    """Fetch real metrics from database"""
    try:
        response = requests.get(f"{API_BASE_URL}/api/dashboard/metrics", timeout=5)
        if response.status_code == 200:
            return response.json()
        return None
    except Exception as e:
        st.error(f"Failed to fetch metrics: {e}")
        return None


def fetch_exception_types():
    """Fetch exception type distribution"""
    try:
        response = requests.get(f"{API_BASE_URL}/api/dashboard/exception-types", timeout=5)
        if response.status_code == 200:
            return response.json()
        return []
    except Exception as e:
        st.error(f"Failed to fetch exception types: {e}")
        return []


def fetch_severity_breakdown():
    """Fetch severity breakdown"""
    try:
        response = requests.get(f"{API_BASE_URL}/api/dashboard/severity-breakdown", timeout=5)
        if response.status_code == 200:
            return response.json()
        return {"high": 0, "medium": 0, "low": 0}
    except Exception as e:
        st.error(f"Failed to fetch severity data: {e}")
        return {"high": 0, "medium": 0, "low": 0}


def fetch_recent_exceptions(limit=10):
    """Fetch recent exceptions"""
    try:
        response = requests.get(f"{API_BASE_URL}/api/dashboard/recent-exceptions?limit={limit}", timeout=5)
        if response.status_code == 200:
            return response.json()
        return []
    except Exception as e:
        st.error(f"Failed to fetch recent exceptions: {e}")
        return []


def fetch_vendor_performance():
    """Fetch vendor performance data"""
    try:
        response = requests.get(f"{API_BASE_URL}/api/dashboard/vendor-performance", timeout=5)
        if response.status_code == 200:
            return response.json()
        return []
    except Exception as e:
        st.error(f"Failed to fetch vendor performance: {e}")
        return []


def fetch_trend_data(days=30):
    """Fetch trend data"""
    try:
        response = requests.get(f"{API_BASE_URL}/api/dashboard/trend-data?days={days}", timeout=5)
        if response.status_code == 200:
            return response.json()
        return []
    except Exception as e:
        st.error(f"Failed to fetch trend data: {e}")
        return []


def run_analysis(invoice_number=None, po_number=None):
    """Run P2P analysis"""
    try:
        response = requests.post(
            f"{API_BASE_URL}/api/analyze",
            json={
                "invoice_number": invoice_number,
                "po_number": po_number
            },
            timeout=60
        )
        if response.status_code == 200:
            return response.json()
        else:
            st.error(f"API Error: {response.status_code} - {response.text}")
            return None
    except Exception as e:
        st.error(f"Failed to connect to API: {str(e)}")
        return None


def submit_feedback(session_id, feedback):
    """Submit user feedback"""
    try:
        response = requests.post(
            f"{API_BASE_URL}/api/feedback",
            json={
                "session_id": session_id,
                "feedback": feedback
            },
            timeout=60
        )
        if response.status_code == 200:
            return response.json()
        else:
            st.error(f"Feedback API Error: {response.status_code} - {response.text}")
            return None
    except Exception as e:
        st.error(f"Failed to submit feedback: {str(e)}")
        return None


# Sidebar
with st.sidebar:
    st.image("https://via.placeholder.com/150x50/1f77b4/ffffff?text=P2P+System", use_container_width=True)
    st.title("Navigation")
    
    page = st.radio(
        "Select Page",
        ["🏠 Dashboard", "🔍 Analysis", "📈 Trends", "⚙️ Settings"]
    )
    
    st.divider()
    
    # API Status
    api_status = check_api_health()
    status_color = "🟢" if api_status else "🔴"
    st.write(f"{status_color} API Status: {'Connected' if api_status else 'Disconnected'}")
    
    if not api_status:
        st.warning("API is not running. Start the FastAPI server:\n```python fastapi_backend.py```")
    
    # Refresh button
    if st.button("🔄 Refresh Data"):
        st.rerun()


# Main Content
if page == "🏠 Dashboard":
    st.markdown('<div class="main-header">📊 P2P Exception Management Dashboard</div>', unsafe_allow_html=True)
    
    if not api_status:
        st.error("⚠️ Cannot load dashboard - API is not running")
        st.stop()
    
    # Fetch real metrics
    with st.spinner("Loading dashboard metrics..."):
        metrics = fetch_dashboard_metrics()
    
    if metrics:
        # Key Metrics
        col1, col2, col3, col4 = st.columns(4)
        
        with col1:
            st.metric(
                label="Total Exceptions",
                value=metrics["total_exceptions"],
                delta=None
            )
        
        with col2:
            st.metric(
                label="Blocked Invoices",
                value=metrics["blocked_invoices"],
                delta=None
            )
        
        with col3:
            st.metric(
                label="High Severity",
                value=metrics["high_severity"],
                delta=None
            )
        
        with col4:
            st.metric(
                label="Resolution Rate",
                value=f"{metrics['resolution_rate']}%",
                delta=None
            )
    else:
        st.warning("Could not load metrics from database")
    
    st.divider()
    
    # Charts
    col1, col2 = st.columns(2)
    
    with col1:
        st.subheader("Exception Types Distribution")
        
        exception_types = fetch_exception_types()
        if exception_types:
            exception_df = pd.DataFrame(exception_types)
            fig = px.pie(
                exception_df,
                values='count',
                names='type',
                title="Exception Categories",
                color_discrete_sequence=px.colors.sequential.RdBu
            )
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("No exception data available")
    
    with col2:
        st.subheader("Severity Breakdown")
        
        severity_data = fetch_severity_breakdown()
        if severity_data:
            fig = px.bar(
                x=['High', 'Medium', 'Low'],
                y=[severity_data['high'], severity_data['medium'], severity_data['low']],
                labels={'x': 'Severity', 'y': 'Count'},
                color=['High', 'Medium', 'Low'],
                color_discrete_map={'High': '#ff4b4b', 'Medium': '#ffa500', 'Low': '#00cc00'}
            )
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("No severity data available")
    
    # Recent Exceptions Table
    st.subheader("Recent Exceptions")
    recent = fetch_recent_exceptions(10)
    if recent:
        recent_df = pd.DataFrame(recent)
        st.dataframe(recent_df, use_container_width=True)
    else:
        st.info("No recent exceptions")


# streamlit_app.py - Replace Analysis section

elif page == "🔍 Analysis":
    st.markdown('<div class="main-header">🔍 Invoice Analysis</div>', unsafe_allow_html=True)
    
    if not api_status:
        st.error("⚠️ API is not running")
        st.stop()
    
    # Check if we have analysis results to show
    if st.session_state.analysis_result:
        # SHOW RESULTS FIRST (at the top)
        st.markdown("## 📊 Analysis Results")
        
        if 'selected_invoice' in st.session_state:
            sel = st.session_state.selected_invoice
            col1, col2, col3 = st.columns(3)
            with col1:
                st.metric("Invoice", sel['invoice_number'])
            with col2:
                st.metric("PO Number", sel['po_number'])
            with col3:
                st.metric("Vendor", sel['vendor_id'])
        
        result = st.session_state.analysis_result
        data = result.get("data", {})
        
        # Decision Box
        st.subheader("🎯 Decision")
        anomalies = data.get("anomalies", [])
        has_high = any(a.get('severity') in ['high', 'critical'] for a in anomalies)
        
        if has_high:
            st.error("❌ **BLOCK THIS INVOICE** - High severity issues detected")
        elif len(anomalies) > 3:
            st.warning("⚠️ **HOLD FOR REVIEW** - Multiple anomalies found")
        elif len(anomalies) > 0:
            st.info("ℹ️ **PROCEED WITH CAUTION** - Minor issues detected")
        else:
            st.success("✅ **APPROVE** - No issues found")
        
        st.divider()
        
        # Anomalies
        st.subheader("🚨 Anomalies")
        if anomalies:
            for i, anom in enumerate(anomalies):
                sev = anom.get("severity", "low")
                icon = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "🟢"}.get(sev, "⚪")
                
                with st.expander(f"{icon} {anom.get('type', 'Unknown').replace('_', ' ').title()}", expanded=(i<2)):
                    st.write(f"**Severity:** {sev.upper()}")
                    st.write(f"**Description:** {anom.get('description')}")
        else:
            st.success("No anomalies detected")
        
        # Summary
        st.subheader("📝 Summary")
        summary = data.get("anomalies_summary", "No summary")
        if summary and summary != "No summary":
            st.info(summary)
        else:
            st.warning("No anomaly summary available")
        
        # Root Cause
        st.subheader("🔎 Root Cause")
        root_cause = data.get("root_cause", "No root cause")
        if root_cause and root_cause != "No root cause":
            st.warning(root_cause)
        else:
            st.warning("No root cause analysis available")
        
        # Forecast
        st.subheader("📈 Forecast")
        forecast = data.get("forecast", "No forecast")
        if forecast and forecast != "No forecast":
            st.error(forecast)
        else:
            st.warning("No forecast available")
        
        # Recommendations
        st.subheader("💡 Recommendations")
        recommendations = data.get("recommendations", "No recommendations")
        if recommendations and recommendations != "No recommendations":
            st.success(recommendations)
        else:
            st.warning("No recommendations available")
        
        if st.button("✅ Done - Return to List", type="primary", use_container_width=True):
            st.session_state.analysis_result = None
            st.session_state.selected_invoice = None
            st.rerun()
        st.stop()  # Don't show invoice list when results are displayed
    
    # IF NO RESULTS, SHOW INVOICE LIST
    st.subheader("📋 Unprocessed Invoices")
    
    with st.spinner("Loading invoices..."):
        try:
            response = requests.get(f"{API_BASE_URL}/api/invoices/unprocessed", timeout=10)
            if response.status_code == 200:
                invoices = response.json()
            else:
                invoices = []
                st.error(f"Failed to load: {response.status_code}")
        except Exception as e:
            invoices = []
            st.error(f"Error: {e}")
    
    if not invoices:
        st.info("No unprocessed invoices found")
        st.stop()
    
    # Metrics
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Total Pending", len(invoices))
    with col2:
        high_sev = sum(1 for i in invoices if i['highest_severity'] == 'high')
        st.metric("High Severity", high_sev)
    with col3:
        total_exceptions = sum(i['exception_count'] for i in invoices)
        st.metric("Total Exceptions", total_exceptions)
    with col4:
        avg_overdue = sum(i['days_overdue'] for i in invoices) / len(invoices) if invoices else 0
        st.metric("Avg Days Overdue", f"{avg_overdue:.0f}")
    
    st.divider()
    
    # Display invoices as clickable cards
    st.write("**Click 'Analyze' to perform root cause analysis:**")
    
    for invoice in invoices[:30]:
        with st.container():
            col1, col2, col3, col4, col5 = st.columns([2, 2, 2, 2, 1])
            
            with col1:
                st.write(f"**{invoice['invoice_number']}**")
                st.caption(f"PO: {invoice['po_number']}")
            
            with col2:
                st.write(f"Vendor: {invoice['vendor_id']}")
                st.caption(f"Amount: ${invoice['amount']:,.2f}")
            
            with col3:
                status_icon = "🟡"
                st.write(f"{status_icon} Pending")
                st.caption(f"Exceptions: {invoice['exception_count']}")
            
            with col4:
                severity = invoice['highest_severity']
                severity_display = {
                    'high': '🔴 High',
                    'medium': '🟠 Medium',
                    'low': '🟢 Low',
                    'none': '⚪ None'
                }
                st.write(severity_display.get(severity, '⚪ None'))
                st.caption(f"Overdue: {invoice['days_overdue']} days")
            
            with col5:
                if st.button("Analyze", key=f"btn_{invoice['invoice_number']}", type="primary"):
                    with st.spinner(f"🔄 Analyzing {invoice['invoice_number']}..."):
                        result = run_analysis(
                            invoice_number=invoice['invoice_number'],
                            po_number=invoice['po_number']
                        )
                        
                        if result:
                            st.session_state.analysis_result = result
                            st.session_state.session_id = result.get("data", {}).get("session_id")
                            st.session_state.selected_invoice = invoice
                            st.success("✅ Analysis complete!")
                            st.rerun()
                        else:
                            st.error("❌ Analysis failed")
            
            st.divider()


elif page == "📈 Trends":
    st.markdown('<div class="main-header">📈 Exception Trends</div>', unsafe_allow_html=True)
    
    if not api_status:
        st.error("⚠️ Cannot load trends - API is not running")
        st.stop()
    
    # Time period selector
    col1, col2 = st.columns([3, 1])
    with col2:
        days = st.selectbox("Time Period", [7, 14, 30, 60, 90], index=2)
    
    # Time series chart
    st.subheader("Exception Trends Over Time")
    
    trend_data = fetch_trend_data(days)
    if trend_data:
        trend_df = pd.DataFrame(trend_data)
        trend_df['date'] = pd.to_datetime(trend_df['date'])
        
        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=trend_df['date'], 
            y=trend_df['high'],
            name='High', 
            line=dict(color='#ff4b4b', width=2)
        ))
        fig.add_trace(go.Scatter(
            x=trend_df['date'], 
            y=trend_df['medium'],
            name='Medium', 
            line=dict(color='#ffa500', width=2)
        ))
        fig.add_trace(go.Scatter(
            x=trend_df['date'], 
            y=trend_df['low'],
            name='Low', 
            line=dict(color='#00cc00', width=2)
        ))
        
        fig.update_layout(
            title=f'Daily Exception Count by Severity (Last {days} days)',
            xaxis_title='Date',
            yaxis_title='Count'
        )
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("No trend data available")
    
    # Vendor performance
    st.subheader("Vendor Performance")
    
    vendor_data = fetch_vendor_performance()
    if vendor_data:
        vendor_df = pd.DataFrame(vendor_data)
        st.dataframe(vendor_df, use_container_width=True)
    else:
        st.info("No vendor performance data available")


elif page == "⚙️ Settings":
    st.markdown('<div class="main-header">⚙️ System Settings</div>', unsafe_allow_html=True)
    
    st.subheader("API Configuration")
    api_url = st.text_input("API Base URL", value=API_BASE_URL)
    
    st.subheader("Notification Settings")
    col1, col2 = st.columns(2)
    
    with col1:
        st.checkbox("Email notifications for high severity", value=True)
        st.checkbox("Slack notifications", value=False)
    
    with col2:
        st.checkbox("Daily summary report", value=True)
        st.checkbox("Weekly trends report", value=True)
    
    st.subheader("Threshold Configuration")
    amount_threshold = st.slider("Amount Mismatch Threshold (%)", 0, 20, 5)
    days_overdue_threshold = st.slider("Days Overdue Alert", 0, 90, 30)
    
    if st.button("Save Settings", type="primary"):
        st.success("Settings saved successfully!")


# Footer
st.divider()
st.caption("P2P Exception Management System v1.0 | Powered by LangGraph + FastMCP + ML")