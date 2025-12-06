# root_cause_agent.py
from langgraph_dashboard import prompts
import llm_calling
from langchain_core.messages import AIMessage

async def root_cause_agent_node(state):
    """
    Perform root cause analysis using LLM.
    Uses anomalies_summary and forecast_summary for comprehensive analysis.
    """
    invoice_id = state.invoice_id
    anomalies_summary = state.anomalies_summary if state.anomalies_summary else "No anomalies detected"
    forecast_summary = state.forecast_summary if state.forecast_summary else "No forecast available"
    anomaly_count = len(state.anomalies) if state.anomalies else 0
    
    # Extract invoice-specific context
    invoice_data = state.invoice_data if state.invoice_data else {}
    days_overdue = invoice_data.get("days_overdue", 0)
    amount = invoice_data.get("amount", 0)
    vendor_id = invoice_data.get("vendor_id", "Unknown")
    
    prompt = prompts.root_cause_prompt.format(
        invoice_id=invoice_id,
        anomalies_summary=anomalies_summary,
        forecast=forecast_summary,  # Use concise summary, not full forecast
        anomaly_count=anomaly_count,
        days_overdue=days_overdue,
        amount=amount,
        vendor_id=vendor_id
    )
    
    try:
        llm = llm_calling.get_llm()
        response = await llm.ainvoke([
            {"role": "user", "content": prompt}
        ])
        rca_result = response.content.strip()
        
        print(f"\n🔎 Root Cause Analysis:")
        print(f"   Invoice: {invoice_id}")
        print(f"   Anomalies: {anomaly_count}")
        print(f"   Root Cause: {rca_result[:150]}...\n")
        
    except Exception as e:
        print(f"Error in root cause analysis: {e}")
        rca_result = f"Root cause analysis failed: {str(e)}"
    
    return {
        "root_cause": rca_result,
        "messages": [AIMessage(content=f"Root Cause Analysis for Invoice {invoice_id}:\n{rca_result}")]
    }