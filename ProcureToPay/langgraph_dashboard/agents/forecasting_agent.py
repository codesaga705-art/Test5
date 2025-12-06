# forecasting_agent.py
from langgraph_dashboard import prompts
import llm_calling
from langchain_core.messages import AIMessage
from ..const import mcp_run_ml_tools_server_url
from ..get_mcp_tools import get_data_fetch_tools


async def forecast_node(state):
    """
    Forecast risks using ML tools and generate a summary for downstream use.
    Returns both 'forecast' (detailed) and 'forecast_summary' (concise).
    """
    mcp_url = mcp_run_ml_tools_server_url
    tools = await get_data_fetch_tools(mcp_url)
    
    # Find the forecasting tool
    tool_to_invoke = None
    for tool in tools:
        if tool.name == "run_risk_forecasting":
            tool_to_invoke = tool
            break

    if not tool_to_invoke:
        return {
            "forecast": "No forecasting tool available",
            "forecast_summary": "Forecasting tool unavailable",
            "messages": [AIMessage(content="Error: Forecasting tool not available")]
        }

    # Prepare INVOICE-SPECIFIC data for forecasting
    invoice_data = state.invoice_data if state.invoice_data else {}
    po_data = state.po_data if state.po_data else {}
    
    # Build context-rich payload
    forecast_input = {
        "root_cause": state.root_cause if state.root_cause else "",
        "anomalies": state.anomalies if state.anomalies else [],
        "historical_data": state.historical_data if state.historical_data else {},
        # ADD SPECIFIC INVOICE CONTEXT
        "current_invoice": {
            "invoice_number": state.invoice_id,
            "amount": invoice_data.get("amount", 0),
            "days_overdue": invoice_data.get("days_overdue", 0),
            "vendor_id": invoice_data.get("vendor_id", ""),
            "status": invoice_data.get("status", ""),
            "po_amount": po_data.get("amount", 0)
        }
    }
    
    try:
        forecast_result = await tool_to_invoke.ainvoke(forecast_input)
        
        # Parse if string
        if isinstance(forecast_result, str):
            try:
                import json
                forecast_result = json.loads(forecast_result)
            except:
                pass
                
    except Exception as e:
        print(f"Error in risk forecasting: {e}")
        return {
            "forecast": f"Risk forecasting failed: {str(e)}",
            "forecast_summary": "Forecasting failed",
            "messages": [AIMessage(content=f"Error during forecasting: {str(e)}")]
        }

    # Generate TWO summaries:
    # 1. forecast_summary: Concise for downstream processing
    # 2. forecast: Detailed for user display
    
    # Extract key info for summary
    risk_level = forecast_result.get("risk_level", "unknown") if isinstance(forecast_result, dict) else "unknown"
    risk_score = forecast_result.get("overall_risk_score", 0) if isinstance(forecast_result, dict) else 0
    specific_risks = forecast_result.get("specific_risks", []) if isinstance(forecast_result, dict) else []
    
    # Generate CONCISE summary (for RCA and recommendations)
    summary_prompt = f"""
Generate a 2-3 sentence summary of the forecast for invoice {state.invoice_id}.

Forecast Data: {forecast_result}

Focus on:
- Risk level: {risk_level}
- Risk score: {risk_score}/100
- Most critical upcoming risks

Keep it under 100 words. Output plain text only.
"""

    try:
        llm = llm_calling.get_llm()
        
        # Generate concise summary
        summary_response = await llm.ainvoke([
            {"role": "user", "content": summary_prompt}
        ])
        forecast_summary = summary_response.content.strip()
        
        # Generate detailed forecast
        detailed_prompt = prompts.forecasting_prompt.format(
            invoice_id=state.invoice_id,
            forecast_result=forecast_result,
            invoice_amount=invoice_data.get("amount", 0),
            days_overdue=invoice_data.get("days_overdue", 0),
            vendor_id=invoice_data.get("vendor_id", "")
        )
        
        detailed_response = await llm.ainvoke([
            {"role": "user", "content": detailed_prompt}
        ])
        forecast_detailed = detailed_response.content.strip()
        
    except Exception as e:
        print(f"Error generating forecast summaries: {e}")
        forecast_summary = f"Risk level: {risk_level}, Score: {risk_score}/100"
        forecast_detailed = f"Forecast result: {forecast_result}"

    print(f"\n📈 Forecast Generated:")
    print(f"   Risk Level: {risk_level.upper()}")
    print(f"   Risk Score: {risk_score}/100")
    print(f"   Summary: {forecast_summary[:100]}...\n")

    return {
        "forecast": forecast_detailed,  # Detailed for user display
        "forecast_summary": forecast_summary,  # Concise for downstream agents
        "messages": [AIMessage(content=f"Forecast Summary:\n{forecast_detailed}")]
    }