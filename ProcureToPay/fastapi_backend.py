from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, Dict, Any
import asyncio
import json
from datetime import datetime
import traceback
from sqlalchemy import create_engine, func
from sqlalchemy.orm import sessionmaker
from datetime import datetime, timedelta
from contextlib import asynccontextmanager
import os
from pathlib import Path

# FIX: Use absolute path to database
BASE_DIR = Path(__file__).resolve().parent
DATABASE_PATH = BASE_DIR / "langgraph_dashboard" / "mcp-servers" / "p2p_data.db"
DATABASE_URL = f"sqlite:///{DATABASE_PATH}"

print(f"📁 Database path: {DATABASE_PATH}")
print(f"📁 Database exists: {DATABASE_PATH.exists()}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Startup/shutdown event handler
    Generates fresh unprocessed data when app starts
    """
    # Startup
    print("\n" + "="*70)
    print("🚀 STARTING P2P ROOT CAUSE ANALYSIS API")
    print("="*70)
    
    # Generate unprocessed invoices for analysis
    try:
        print("\n📊 Checking for unprocessed invoices...")
        
        if SessionLocal is not None:
            db = SessionLocal()
            unprocessed_count = db.query(Invoice).filter(Invoice.status == "pending").count()
            db.close()
            
            print(f"Found {unprocessed_count} unprocessed invoices")
            
            # Generate more if we have less than 10
            if unprocessed_count < 10:
                print("🔄 Generating fresh unprocessed invoices...")
                from langgraph_dashboard.mcp_servers.generate_unprocessed_data import generate_unprocessed_invoices
                generate_unprocessed_invoices(count=15)
                print("✅ Fresh data generated!")
        else:
            print("⚠️ Database not available - skipping data generation")
            
    except Exception as e:
        print(f"⚠️ Could not generate unprocessed data: {e}")
        print("Continuing anyway...")
    
    print("\n" + "="*70)
    print("✅ API READY - Navigate to http://localhost:8000")
    print("="*70 + "\n")
    
    yield
    
    # Shutdown
    print("\n👋 Shutting down API...")


# Update FastAPI app initialization
app = FastAPI(
    title="P2P Root Cause Analysis API",
    lifespan=lifespan
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Database connection
try:
    # Ensure directory exists
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    
    engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    print(f"✅ Database connection established: {DATABASE_PATH}")
except Exception as e:
    print(f"❌ Database connection failed: {e}")
    engine = None
    SessionLocal = None

# Import the database models
try:
    import sys
    mcp_servers_path = str(BASE_DIR / 'langgraph_dashboard' / 'mcp-servers')
    if mcp_servers_path not in sys.path:
        sys.path.insert(0, mcp_servers_path)
    
    from fetch_data_server import PurchaseOrder, GoodsReceipt, Invoice, ExceptionLog
    print("✅ Database models imported")
except Exception as e:
    print(f"❌ Could not import database models: {e}")
    traceback.print_exc()

# Import the LangGraph workflow
try:
    from langgraph_dashboard.langgraph import compiled_workflow, P2PState
    print("✅ Successfully imported compiled_workflow and P2PState")
except ImportError as e:
    compiled_workflow = None
    P2PState = None
    print(f"❌ Could not import compiled_workflow: {e}")
    traceback.print_exc()


# Request/Response Models
class AnalysisRequest(BaseModel):
    invoice_number: Optional[str] = None
    po_number: Optional[str] = None
    vendor_id: Optional[str] = None
    user_feedback: Optional[str] = None


class AnalysisResponse(BaseModel):
    status: str
    data: Dict[str, Any]
    messages: list
    timestamp: str


class FeedbackRequest(BaseModel):
    session_id: str
    feedback: str


# In-memory session storage
sessions = {}


@app.get("/")
async def root():
    return {
        "message": "P2P Root Cause Analysis API",
        "version": "1.0.0",
        "database_path": str(DATABASE_PATH),
        "database_exists": DATABASE_PATH.exists(),
        "endpoints": {
            "POST /api/analyze": "Start new analysis",
            "POST /api/feedback": "Submit user feedback",
            "GET /api/session/{session_id}": "Get session state",
            "GET /api/health": "Health check"
        }
    }


@app.get("/api/health")
async def health_check():
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "workflow_loaded": compiled_workflow is not None,
        "database_connected": SessionLocal is not None,
        "database_path": str(DATABASE_PATH),
        "database_exists": DATABASE_PATH.exists()
    }


@app.post("/api/analyze", response_model=AnalysisResponse)
async def start_analysis(request: AnalysisRequest):
    try:
        if compiled_workflow is None:
            raise HTTPException(
                status_code=500, 
                detail="Workflow not loaded. Check that langgraph_dashboard package is properly installed."
            )
        
        session_id = f"session_{datetime.now().timestamp()}"
        
        print(f"\n{'='*70}")
        print(f"Starting analysis for session: {session_id}")
        print(f"Request: {request}")
        print(f"{'='*70}\n")
        
        initial_state = {
            "invoice_id": request.invoice_number or "AUTO_GEN",
            "po_data": None,
            "gr_data": None,
            "invoice_data": None,
            "historical_data": None,
            "anomalies": None,
            "anomalies_summary": "",
            "root_cause": None,
            "forecast": None,
            "forecast_summary": "",  # NEW: Initialize forecast_summary
            "recommendations": None,
            "user_feedback": None,  # No feedback = fresh analysis
            "satisfied": False,
            "feedback_count": 0,
            "messages": [],
            "ml_analysis_done": False  # NEW: Always start fresh
        }
        
        config = {"configurable": {"thread_id": session_id}}
        
        # Execute workflow
        final_state = None
        step_count = 0
        
        try:
            print("Starting workflow execution...")
            async for state_update in compiled_workflow.astream(initial_state, config):
                step_count += 1
                node_name = list(state_update.keys())[0] if state_update else "unknown"
                print(f"Step {step_count}: Node '{node_name}' completed")
                
                node_output = state_update.get(node_name, {})
                
                if final_state is None:
                    final_state = dict(initial_state)
                
                final_state.update(node_output)
                print(f"  Updated keys: {list(node_output.keys())}")
                
        except Exception as workflow_error:
            print(f"\n❌ Workflow execution failed at step {step_count}")
            print(f"Error type: {type(workflow_error).__name__}")
            print(f"Error message: {str(workflow_error)}")
            print("\nFull traceback:")
            traceback.print_exc()
            
            raise HTTPException(
                status_code=500,
                detail={
                    "error": "Workflow execution failed",
                    "step": step_count,
                    "error_type": type(workflow_error).__name__,
                    "error_message": str(workflow_error),
                    "traceback": traceback.format_exc()
                }
            )
        
        if final_state is None:
            raise HTTPException(
                status_code=500,
                detail="Workflow did not produce any state"
            )
        
        print(f"\n✅ Workflow completed successfully after {step_count} steps")
        
        # Store session
        sessions[session_id] = {
            "state": final_state,
            "created_at": datetime.now().isoformat()
        }
        
        # Prepare response
        return AnalysisResponse(
            status="completed",
            data={
                "session_id": session_id,
                "anomalies": final_state.get("anomalies", []),
                "anomalies_summary": final_state.get("anomalies_summary", ""),
                "root_cause": final_state.get("root_cause", ""),
                "forecast": final_state.get("forecast", ""),
                "recommendations": final_state.get("recommendations", "")
            },
            messages=[str(m) for m in final_state.get("messages", [])],
            timestamp=datetime.now().isoformat()
        )
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"\n❌ Unexpected error in start_analysis:")
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/dashboard/metrics")
async def get_dashboard_metrics():
    if SessionLocal is None:
        raise HTTPException(status_code=500, detail="Database not available")
    
    db = SessionLocal()
    try:
        total_exceptions = db.query(ExceptionLog).filter(ExceptionLog.resolved == False).count()
        blocked_invoices = db.query(Invoice).filter(Invoice.is_blocked == True).count()
        high_severity = db.query(ExceptionLog).filter(
            ExceptionLog.severity == "high",
            ExceptionLog.resolved == False
        ).count()
        
        total_all_exceptions = db.query(ExceptionLog).count()
        resolved_exceptions = db.query(ExceptionLog).filter(ExceptionLog.resolved == True).count()
        resolution_rate = (resolved_exceptions / total_all_exceptions * 100) if total_all_exceptions > 0 else 0
        
        return {
            "total_exceptions": total_exceptions,
            "blocked_invoices": blocked_invoices,
            "high_severity": high_severity,
            "resolution_rate": round(resolution_rate, 1)
        }
    finally:
        db.close()


@app.get("/api/invoices/unprocessed")
async def get_unprocessed_invoices():
    if SessionLocal is None:
        raise HTTPException(status_code=500, detail="Database not available")
    
    db = SessionLocal()
    try:
        invoices = db.query(Invoice).filter(
            Invoice.status == "pending"
        ).order_by(
            Invoice.days_overdue.desc()
        ).limit(100).all()
        
        result = []
        for inv in invoices:
            exception_count = db.query(ExceptionLog).filter(
                ExceptionLog.invoice_number == inv.invoice_number,
                ExceptionLog.resolved == False
            ).count()
            
            severities = db.query(ExceptionLog.severity).filter(
                ExceptionLog.invoice_number == inv.invoice_number,
                ExceptionLog.resolved == False
            ).all()
            
            highest_severity = "none"
            if severities:
                severity_list = [s[0] for s in severities]
                if "high" in severity_list:
                    highest_severity = "high"
                elif "medium" in severity_list:
                    highest_severity = "medium"
                elif "low" in severity_list:
                    highest_severity = "low"
            
            result.append({
                "invoice_number": inv.invoice_number,
                "po_number": inv.po_number,
                "vendor_id": inv.vendor_id,
                "amount": inv.amount,
                "status": inv.status,
                "days_overdue": inv.days_overdue,
                "exception_count": exception_count,
                "highest_severity": highest_severity,
                "invoice_date": inv.invoice_date.isoformat() if inv.invoice_date else None,
                "due_date": inv.due_date.isoformat() if inv.due_date else None
            })
        
        return result
    finally:
        db.close()


# Add remaining endpoints here...
# (dashboard endpoints, feedback, etc.)


@app.get("/api/dashboard/exception-types")
async def get_exception_types():
    """
    Get distribution of exception types
    """
    if SessionLocal is None:
        raise HTTPException(status_code=500, detail="Database not available")
    
    db = SessionLocal()
    try:
        # Group by exception type
        results = db.query(
            ExceptionLog.exception_type,
            func.count(ExceptionLog.id).label('count')
        ).filter(
            ExceptionLog.resolved == False
        ).group_by(ExceptionLog.exception_type).all()
        
        return [
            {"type": row.exception_type, "count": row.count}
            for row in results
        ]
    finally:
        db.close()


@app.get("/api/dashboard/severity-breakdown")
async def get_severity_breakdown():
    """
    Get breakdown by severity
    """
    if SessionLocal is None:
        raise HTTPException(status_code=500, detail="Database not available")
    
    db = SessionLocal()
    try:
        results = db.query(
            ExceptionLog.severity,
            func.count(ExceptionLog.id).label('count')
        ).filter(
            ExceptionLog.resolved == False
        ).group_by(ExceptionLog.severity).all()
        
        # Convert to dict for easy lookup
        severity_map = {row.severity: row.count for row in results}
        
        return {
            "high": severity_map.get("high", 0),
            "medium": severity_map.get("medium", 0),
            "low": severity_map.get("low", 0)
        }
    finally:
        db.close()


@app.get("/api/dashboard/recent-exceptions")
async def get_recent_exceptions(limit: int = 10):
    """
    Get recent exceptions
    """
    if SessionLocal is None:
        raise HTTPException(status_code=500, detail="Database not available")
    
    db = SessionLocal()
    try:
        exceptions = db.query(ExceptionLog).order_by(
            ExceptionLog.detected_date.desc()
        ).limit(limit).all()
        
        result = []
        for exc in exceptions:
            # Calculate time ago
            time_diff = datetime.now() - exc.detected_date
            if time_diff.days > 0:
                time_ago = f"{time_diff.days} day{'s' if time_diff.days > 1 else ''} ago"
            elif time_diff.seconds >= 3600:
                hours = time_diff.seconds // 3600
                time_ago = f"{hours} hour{'s' if hours > 1 else ''} ago"
            else:
                minutes = time_diff.seconds // 60
                time_ago = f"{minutes} minute{'s' if minutes > 1 else ''} ago"
            
            result.append({
                "invoice": exc.invoice_number,
                "type": exc.exception_type.replace("_", " ").title(),
                "severity": exc.severity.title(),
                "detected": time_ago,
                "status": "Resolved" if exc.resolved else "Open"
            })
        
        return result
    finally:
        db.close()


@app.get("/api/dashboard/vendor-performance")
async def get_vendor_performance():
    """
    Get vendor performance metrics
    """
    if SessionLocal is None:
        raise HTTPException(status_code=500, detail="Database not available")
    
    db = SessionLocal()
    try:
        # Get all invoices grouped by vendor
        vendors = {}
        invoices = db.query(Invoice).all()
        
        for inv in invoices:
            vendor_id = inv.vendor_id
            if vendor_id not in vendors:
                vendors[vendor_id] = {
                    "vendor": vendor_id,
                    "total_invoices": 0,
                    "blocked_invoices": 0,
                    "total_overdue_days": 0,
                    "exception_rate": 0,
                    "avg_days_overdue": 0
                }
            
            vendors[vendor_id]["total_invoices"] += 1
            if inv.is_blocked:
                vendors[vendor_id]["blocked_invoices"] += 1
            vendors[vendor_id]["total_overdue_days"] += inv.days_overdue
        
        # Calculate rates and averages
        for vendor in vendors.values():
            if vendor["total_invoices"] > 0:
                vendor["exception_rate"] = round(
                    vendor["blocked_invoices"] / vendor["total_invoices"] * 100, 1
                )
                vendor["avg_days_overdue"] = round(
                    vendor["total_overdue_days"] / vendor["total_invoices"], 1
                )
        
        return list(vendors.values())
    finally:
        db.close()


@app.get("/api/dashboard/trend-data")
async def get_trend_data(days: int = 30):
    """
    Get exception trend data over time
    """
    if SessionLocal is None:
        raise HTTPException(status_code=500, detail="Database not available")
    
    db = SessionLocal()
    try:
        # Generate date range
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days)
        
        # Get exceptions in date range
        exceptions = db.query(ExceptionLog).filter(
            ExceptionLog.detected_date >= start_date,
            ExceptionLog.detected_date <= end_date
        ).all()
        
        # Group by date and severity
        from collections import defaultdict
        daily_data = defaultdict(lambda: {"high": 0, "medium": 0, "low": 0})
        
        for exc in exceptions:
            date_key = exc.detected_date.date().isoformat()
            severity = exc.severity.lower()
            if severity in ["high", "medium", "low"]:
                daily_data[date_key][severity] += 1
        
        # Convert to list format for frontend
        result = []
        current_date = start_date.date()
        while current_date <= end_date.date():
            date_str = current_date.isoformat()
            result.append({
                "date": date_str,
                "high": daily_data[date_str]["high"],
                "medium": daily_data[date_str]["medium"],
                "low": daily_data[date_str]["low"]
            })
            current_date += timedelta(days=1)
        
        return result
    finally:
        db.close()


@app.get("/api/invoices")
async def get_all_invoices(
    status: Optional[str] = None,
    limit: int = 50
):
    """
    Get all invoices with optional filtering
    """
    if SessionLocal is None:
        raise HTTPException(status_code=500, detail="Database not available")
    
    db = SessionLocal()
    try:
        query = db.query(Invoice)
        
        if status:
            if status == "blocked":
                query = query.filter(Invoice.is_blocked == True)
            elif status == "paid":
                query = query.filter(Invoice.status == "paid")
            elif status == "pending":
                query = query.filter(Invoice.status == "pending")
        
        invoices = query.limit(limit).all()
        
        return [{
            "invoice_number": inv.invoice_number,
            "po_number": inv.po_number,
            "vendor_id": inv.vendor_id,
            "amount": inv.amount,
            "status": inv.status,
            "days_overdue": inv.days_overdue,
            "is_blocked": inv.is_blocked
        } for inv in invoices]
    finally:
        db.close()


@app.post("/api/feedback")
async def submit_feedback(request: FeedbackRequest):
    """
    Submit user feedback and re-run ONLY forecast + recommendations
    (optimized - doesn't re-run entire workflow)
    """
    try:
        if request.session_id not in sessions:
            raise HTTPException(status_code=404, detail="Session not found")
        
        if P2PState is None:
            raise HTTPException(status_code=500, detail="P2PState not loaded")
        
        print(f"\n{'='*70}")
        print(f"Processing feedback for session: {request.session_id}")
        print(f"Feedback: {request.feedback}")
        print(f"{'='*70}\n")
        
        session = sessions[request.session_id]
        current_state = session["state"]
        
        # Check feedback limit
        if current_state.get("feedback_count", 0) >= 3:
            print("⚠️ Maximum feedback attempts reached")
            return {
                "status": "max_attempts_reached",
                "satisfied": True,
                "data": {
                    "anomalies": current_state.get("anomalies", []),
                    "anomalies_summary": current_state.get("anomalies_summary", ""),
                    "root_cause": current_state.get("root_cause", ""),
                    "forecast": current_state.get("forecast", ""),
                    "recommendations": current_state.get("recommendations", "")
                },
                "messages": ["Maximum feedback attempts (3) reached."],
                "feedback_count": current_state.get("feedback_count", 0)
            }
        
        # OPTIMIZED: Only update forecast + recommendations based on feedback
        from langgraph_dashboard.agents.recommendation_agent import recommendation_node
        from langgraph_dashboard.agents.forecasting_agent import forecast_node
        
        # Update state with feedback
        current_state["user_feedback"] = request.feedback
        current_state["feedback_count"] = current_state.get("feedback_count", 0) + 1
        
        # Convert dict to P2PState object for agent nodes
        print("Converting state to P2PState object...")
        state_obj = P2PState(**current_state)
        
        # Re-run forecast with feedback context
        print("Re-running forecast with user feedback...")
        forecast_result = await forecast_node(state_obj)
        current_state.update(forecast_result)
        
        # Update state_obj with new forecast
        state_obj = P2PState(**current_state)
        
        # Re-run recommendations with feedback
        print("Re-running recommendations with user feedback...")
        recommendation_result = await recommendation_node(state_obj)
        current_state.update(recommendation_result)
        
        # Mark as satisfied after processing feedback
        current_state["satisfied"] = True
        
        print(f"\n✅ Feedback processing completed (optimized)")
        print(f"Feedback count: {current_state.get('feedback_count', 0)}")
        
        # Update session
        sessions[request.session_id]["state"] = current_state
        
        return {
            "status": "processed",
            "satisfied": True,
            "data": {
                "anomalies": current_state.get("anomalies", []),
                "anomalies_summary": current_state.get("anomalies_summary", ""),
                "root_cause": current_state.get("root_cause", ""),
                "forecast": current_state.get("forecast", ""),
                "recommendations": current_state.get("recommendations", "")
            },
            "messages": [str(m) for m in current_state.get("messages", [])],
            "feedback_count": current_state.get("feedback_count", 0)
        }
        
    except Exception as e:
        print(f"❌ Feedback processing error: {e}")
        traceback.print_exc()
        raise HTTPException(
            status_code=500, 
            detail={
                "error": "Feedback processing failed",
                "error_type": type(e).__name__,
                "error_message": str(e),
                "traceback": traceback.format_exc()
            }
        )


@app.get("/api/session/{session_id}")
async def get_session(session_id: str):
    """
    Retrieve session state
    """
    if session_id not in sessions:
        raise HTTPException(status_code=404, detail="Session not found")
    
    session = sessions[session_id]
    state = session["state"]
    
    return {
        "session_id": session_id,
        "created_at": session["created_at"],
        "state": {
            "anomalies": state.get("anomalies"),
            "anomalies_summary": state.get("anomalies_summary"),
            "root_cause": state.get("root_cause"),
            "forecast": state.get("forecast"),
            "recommendations": state.get("recommendations"),
            "satisfied": state.get("satisfied"),
            "feedback_count": state.get("feedback_count", 0)
        }
    }


@app.get("/api/sessions")
async def list_sessions():
    """
    List all active sessions
    """
    return {
        "total_sessions": len(sessions),
        "sessions": [
            {
                "session_id": sid,
                "created_at": data["created_at"],
                "satisfied": data["state"].get("satisfied", False)
            }
            for sid, data in sessions.items()
        ]
    }


@app.delete("/api/session/{session_id}")
async def delete_session(session_id: str):
    """
    Delete a session
    """
    if session_id not in sessions:
        raise HTTPException(status_code=404, detail="Session not found")
    
    del sessions[session_id]
    return {"status": "deleted", "session_id": session_id}


if __name__ == "__main__":
    import uvicorn
    print("\n" + "="*70)
    print("Starting P2P Root Cause Analysis API")
    print(f"Database: {DATABASE_PATH}")
    print("="*70 + "\n")
    uvicorn.run(app, host="0.0.0.0", port=8000)