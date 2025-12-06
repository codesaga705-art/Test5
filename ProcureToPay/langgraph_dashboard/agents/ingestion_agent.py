from ..const import mcp_fetch_data_server_url
from ..get_mcp_tools import get_data_fetch_tools


async def ingestion_node(state):
    """
    Fetch ALL available P2P data for comprehensive analysis.
    We need the full historical context to identify patterns and anomalies.
    """
    
    mcp_url = mcp_fetch_data_server_url
    tools = await get_data_fetch_tools(mcp_url)
    
    invoice_id = state.invoice_id
    
    # Fetch ALL data from all available tools
    fetched_data = {}
    
    for tool in tools:
        try:
            # Extract clean name
            clean_name = tool.name.replace("fetch_", "")
            
            # Fetch ALL data - no filtering
            if tool.name == "fetch_purchase_orders":
                result = await tool.ainvoke({})  # Get ALL POs
            
            elif tool.name == "fetch_goods_receipts":
                result = await tool.ainvoke({})  # Get ALL GRs
            
            elif tool.name == "fetch_invoices":
                result = await tool.ainvoke({})  # Get ALL invoices
            
            elif tool.name == "fetch_exception_logs":
                result = await tool.ainvoke({})  # Get ALL exceptions (resolved + unresolved)
            
            elif tool.name == "fetch_vendor_metrics":
                result = await tool.ainvoke({})  # Get ALL vendor metrics
            
            elif tool.name == "reset_database":
                continue  # Skip this tool
            
            else:
                result = await tool.ainvoke({})  # Get all for any other tool
            
            # Parse result if it's a JSON string
            if isinstance(result, str):
                try:
                    import json
                    result = json.loads(result)
                except:
                    print(f"⚠️ Could not parse JSON from {tool.name}")
            
            fetched_data[clean_name] = result
            
            # Log what we fetched
            if result:
                if isinstance(result, list):
                    print(f"✅ Fetched {len(result)} {clean_name} records")
                elif isinstance(result, dict):
                    print(f"✅ Fetched {clean_name} data")
            else:
                print(f"⚠️ {tool.name} returned empty result")
            
        except Exception as e:
            print(f"⚠️ Failed to fetch {tool.name}: {e}")
            import traceback
            traceback.print_exc()
            fetched_data[clean_name] = []
    
    # Find the SPECIFIC invoice we're analyzing
    target_invoice = None
    target_po = None
    target_gr = None
    
    # Find target invoice
    all_invoices = fetched_data.get("invoices", [])
    if isinstance(all_invoices, list):
        target_invoice = next((inv for inv in all_invoices if inv.get("invoice_number") == invoice_id), None)
        if target_invoice:
            print(f"🎯 Target Invoice: {invoice_id} | Amount: ${target_invoice.get('amount', 0):,.2f}")
            po_number = target_invoice.get("po_number")
            
            # Find related PO
            all_pos = fetched_data.get("purchase_orders", [])
            if isinstance(all_pos, list):
                target_po = next((po for po in all_pos if po.get("po_number") == po_number), None)
                if target_po:
                    print(f"🎯 Related PO: {po_number}")
                    
                    # Find related GR
                    all_grs = fetched_data.get("goods_receipts", [])
                    if isinstance(all_grs, list):
                        target_gr = next((gr for gr in all_grs if gr.get("po_number") == po_number), None)
                        if target_gr:
                            print(f"🎯 Related GR: {target_gr.get('gr_number')}")
        else:
            print(f"⚠️ Target invoice {invoice_id} not found in database")
    
    # Build comprehensive historical data
    historical_data = {
        "all_invoices": all_invoices,
        "all_purchase_orders": fetched_data.get("purchase_orders", []),
        "all_goods_receipts": fetched_data.get("goods_receipts", []),
        "all_exceptions": fetched_data.get("exception_logs", []),
        "vendor_metrics": fetched_data.get("vendor_metrics", []),
        "total_records": {
            "invoices": len(all_invoices),
            "pos": len(fetched_data.get("purchase_orders", [])),
            "grs": len(fetched_data.get("goods_receipts", [])),
            "exceptions": len(fetched_data.get("exception_logs", []))
        }
    }
    
    # Build return state
    return_state = {
        "po_data": target_po or {},
        "gr_data": target_gr or {},
        "invoice_data": target_invoice or {},
        "historical_data": historical_data,
    }
    
    # ONLY preserve ML analysis if this is a feedback iteration
    # For new invoice analysis, always regenerate ML
    if state.user_feedback and state.ml_analysis_done:
        print("♻️ Preserving ML analysis for feedback iteration")
        return_state.update({
            "anomalies": state.anomalies,
            "anomalies_summary": state.anomalies_summary,
            "forecast": state.forecast,
            "forecast_summary": state.forecast_summary,
            "ml_analysis_done": True
        })
    else:
        print("🆕 Fresh invoice analysis - ML will be regenerated")
    
    # Log summary
    print(f"\n📊 Ingestion Summary:")
    print(f"   Target Invoice: {'✅' if target_invoice else '❌'} {invoice_id}")
    print(f"   Related PO: {'✅' if target_po else '❌'}")
    print(f"   Related GR: {'✅' if target_gr else '❌'}")
    print(f"   Historical Records:")
    print(f"      • {len(all_invoices)} invoices")
    print(f"      • {len(fetched_data.get('purchase_orders', []))} purchase orders")
    print(f"      • {len(fetched_data.get('goods_receipts', []))} goods receipts")
    print(f"      • {len(fetched_data.get('exception_logs', []))} exceptions\n")
    
    return return_state