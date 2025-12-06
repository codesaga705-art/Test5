from fastmcp import FastMCP
from sqlalchemy import Column, Integer, String, Float, DateTime, Boolean
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from datetime import datetime, timedelta
import random
import os

DATABASE_URL = "sqlite:///./p2p_data.db"

engine = create_engine(
    DATABASE_URL, connect_args={"check_same_thread": False}
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# Database Models
class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"
    
    id = Column(Integer, primary_key=True, index=True)
    po_number = Column(String, unique=True, index=True)
    vendor_id = Column(String, index=True)
    amount = Column(Float)
    quantity = Column(Integer)
    status = Column(String)
    created_date = Column(DateTime)
    approved_date = Column(DateTime)
    days_to_approve = Column(Integer)

class GoodsReceipt(Base):
    __tablename__ = "goods_receipts"
    
    id = Column(Integer, primary_key=True, index=True)
    gr_number = Column(String, unique=True, index=True)
    po_number = Column(String, index=True)
    received_quantity = Column(Integer)
    damaged_quantity = Column(Integer)
    received_date = Column(DateTime)
    days_since_po = Column(Integer)

class Invoice(Base):
    __tablename__ = "invoices"
    
    id = Column(Integer, primary_key=True, index=True)
    invoice_number = Column(String, unique=True, index=True)
    po_number = Column(String, index=True)
    vendor_id = Column(String, index=True)
    amount = Column(Float)
    tax_amount = Column(Float)
    invoice_date = Column(DateTime)
    due_date = Column(DateTime)
    payment_date = Column(DateTime, nullable=True)
    status = Column(String)
    days_overdue = Column(Integer)
    is_blocked = Column(Boolean, default=False)

class ExceptionLog(Base):
    __tablename__ = "exception_logs"
    
    id = Column(Integer, primary_key=True, index=True)
    invoice_number = Column(String, index=True)
    exception_type = Column(String)
    severity = Column(String)
    description = Column(String)
    detected_date = Column(DateTime)
    resolved = Column(Boolean, default=False)

# FORCE RESET - Drop and recreate tables
Base.metadata.drop_all(bind=engine)
Base.metadata.create_all(bind=engine)

# Initialize with sample data
def init_sample_data():
    db = SessionLocal()
    
    # Create sample data
    vendors = ["VEN_001", "VEN_002", "VEN_003", "NEW_VEN_004"]
    
    # Exception types with their probability and severity distribution
    exception_types = [
        ("amount_mismatch", {"high": 0.3, "medium": 0.5, "low": 0.2}),
        ("payment_delay", {"high": 0.4, "medium": 0.4, "low": 0.2}),
        ("duplicate_invoice", {"high": 0.2, "medium": 0.6, "low": 0.2}),
        ("po_gr_mismatch", {"high": 0.25, "medium": 0.5, "low": 0.25}),
        ("tax_calculation_error", {"high": 0.15, "medium": 0.6, "low": 0.25}),
        ("missing_approval", {"high": 0.5, "medium": 0.3, "low": 0.2}),
        ("vendor_compliance", {"high": 0.35, "medium": 0.45, "low": 0.2})
    ]
    
    for i in range(1, 400):
        # Create PO
        po_date = datetime.now() - timedelta(days=random.randint(30, 120))
        approved_date = po_date + timedelta(days=random.randint(1, 10))
        
        po = PurchaseOrder(
            po_number=f"PO_{1000+i}",
            vendor_id=random.choice(vendors),
            amount=round(random.uniform(5000, 150000), 2),
            quantity=random.randint(10, 500),
            status="approved",
            created_date=po_date,
            approved_date=approved_date,
            days_to_approve=(approved_date - po_date).days
        )
        db.add(po)
        
        # Create GR
        gr_date = approved_date + timedelta(days=random.randint(5, 20))
        damaged = random.randint(0, int(po.quantity * 0.1))
        
        gr = GoodsReceipt(
            gr_number=f"GR_{2000+i}",
            po_number=po.po_number,
            received_quantity=po.quantity - damaged,
            damaged_quantity=damaged,
            received_date=gr_date,
            days_since_po=(gr_date - po_date).days
        )
        db.add(gr)
        
        # Create Invoice
        invoice_date = gr_date + timedelta(days=random.randint(1, 15))
        due_date = invoice_date + timedelta(days=30)
        
        # Introduce some anomalies
        invoice_amount = po.amount
        has_amount_issue = random.random() < 0.25
        if has_amount_issue:
            invoice_amount *= random.uniform(0.85, 1.20)
        
        # Variable overdue days with more range
        days_overdue = 0
        if random.random() < 0.35:  # 35% chance of being overdue
            days_overdue = random.choice([
                random.randint(1, 15),    # Minor delays
                random.randint(16, 45),   # Medium delays
                random.randint(46, 90)    # Major delays
            ])
        
        is_blocked = days_overdue > 20 or has_amount_issue or random.random() < 0.20
        
        inv = Invoice(
            invoice_number=f"INV_{3000+i}",
            po_number=po.po_number,
            vendor_id=po.vendor_id,
            amount=round(invoice_amount, 2),
            tax_amount=round(invoice_amount * 0.18, 2),
            invoice_date=invoice_date,
            due_date=due_date,
            payment_date=None if is_blocked else due_date + timedelta(days=random.randint(-5, 5)),
            status="blocked" if is_blocked else "paid",
            days_overdue=days_overdue,
            is_blocked=is_blocked
        )
        db.add(inv)
        
        # Create multiple exception logs with varied types and severities
        num_exceptions = random.randint(1, 4) if is_blocked else random.randint(0, 2)
        
        for _ in range(num_exceptions):
            # Randomly select exception type
            exc_type, severity_dist = random.choice(exception_types)
            
            # Determine severity based on distribution
            severity_roll = random.random()
            if severity_roll < severity_dist["high"]:
                severity = "high"
            elif severity_roll < severity_dist["high"] + severity_dist["medium"]:
                severity = "medium"
            else:
                severity = "low"
            
            # Boost severity for critical conditions
            if days_overdue > 60:
                severity = "high"
            elif exc_type == "amount_mismatch" and abs(invoice_amount - po.amount) > po.amount * 0.15:
                severity = "high"
            
            # Generate contextual descriptions
            descriptions = {
                "amount_mismatch": f"Invoice amount ${invoice_amount:.2f} differs from PO amount ${po.amount:.2f}",
                "payment_delay": f"Payment overdue by {days_overdue} days for invoice {inv.invoice_number}",
                "duplicate_invoice": f"Potential duplicate detected for PO {po.po_number}",
                "po_gr_mismatch": f"Quantity mismatch: PO qty {po.quantity} vs GR qty {gr.received_quantity}",
                "tax_calculation_error": f"Tax amount verification failed for invoice {inv.invoice_number}",
                "missing_approval": f"Invoice {inv.invoice_number} missing required approval signatures",
                "vendor_compliance": f"Vendor {po.vendor_id} compliance documentation incomplete"
            }
            
            # Some exceptions should be resolved
            is_resolved = random.random() < 0.25  # 25% resolution rate
            
            exc = ExceptionLog(
                invoice_number=inv.invoice_number,
                exception_type=exc_type,
                severity=severity,
                description=descriptions.get(exc_type, f"Exception detected for {inv.invoice_number}"),
                detected_date=datetime.now() - timedelta(days=random.randint(1, 30)),
                resolved=is_resolved
            )
            db.add(exc)
    
    db.commit()
    print(f"✅ Created {db.query(PurchaseOrder).count()} purchase orders")
    print(f"✅ Created {db.query(Invoice).count()} invoices")
    print(f"✅ Created {db.query(ExceptionLog).count()} exceptions")
    db.close()

init_sample_data()

# FastMCP Server
mcp = FastMCP("Fetch-Data-Server")

@mcp.tool()
def fetch_purchase_orders(po_number: str = None) -> list:
    """
    Fetch purchase order data
    If po_number is provided, fetch specific PO, otherwise fetch all
    """
    db = SessionLocal()
    
    if po_number:
        pos = db.query(PurchaseOrder).filter(PurchaseOrder.po_number == po_number).all()
    else:
        pos = db.query(PurchaseOrder).limit(50).all()
    
    result = [{
        "po_number": po.po_number,
        "vendor_id": po.vendor_id,
        "amount": po.amount,
        "quantity": po.quantity,
        "status": po.status,
        "created_date": po.created_date.isoformat() if po.created_date else None,
        "days_to_approve": po.days_to_approve
    } for po in pos]
    
    db.close()
    return result

@mcp.tool()
def fetch_goods_receipts(po_number: str = None) -> list:
    """
    Fetch goods receipt data
    If po_number is provided, fetch GRs for that PO
    """
    db = SessionLocal()
    
    if po_number:
        grs = db.query(GoodsReceipt).filter(GoodsReceipt.po_number == po_number).all()
    else:
        grs = db.query(GoodsReceipt).limit(50).all()
    
    result = [{
        "gr_number": gr.gr_number,
        "po_number": gr.po_number,
        "received_quantity": gr.received_quantity,
        "damaged_quantity": gr.damaged_quantity,
        "received_date": gr.received_date.isoformat() if gr.received_date else None,
        "days_since_po": gr.days_since_po
    } for gr in grs]
    
    db.close()
    return result

@mcp.tool()
def fetch_invoices(invoice_number: str = None, status: str = None) -> list:
    """
    Fetch invoice data
    Filter by invoice_number or status (blocked/paid/pending)
    """
    db = SessionLocal()
    
    query = db.query(Invoice)
    
    if invoice_number:
        query = query.filter(Invoice.invoice_number == invoice_number)
    if status:
        query = query.filter(Invoice.status == status)
    
    invoices = query.limit(50).all()
    
    result = [{
        "invoice_number": inv.invoice_number,
        "po_number": inv.po_number,
        "vendor_id": inv.vendor_id,
        "amount": inv.amount,
        "tax_amount": inv.tax_amount,
        "invoice_date": inv.invoice_date.isoformat() if inv.invoice_date else None,
        "due_date": inv.due_date.isoformat() if inv.due_date else None,
        "status": inv.status,
        "days_overdue": inv.days_overdue,
        "is_blocked": inv.is_blocked
    } for inv in invoices]
    
    db.close()
    return result

@mcp.tool()
def fetch_exception_logs(resolved: bool = None) -> list:
    """
    Fetch exception logs
    Filter by resolved status if provided
    """
    db = SessionLocal()
    
    query = db.query(ExceptionLog)
    
    if resolved is not None:
        query = query.filter(ExceptionLog.resolved == resolved)
    
    exceptions = query.limit(100).all()
    
    result = [{
        "id": exc.id,
        "invoice_number": exc.invoice_number,
        "exception_type": exc.exception_type,
        "severity": exc.severity,
        "description": exc.description,
        "detected_date": exc.detected_date.isoformat() if exc.detected_date else None,
        "resolved": exc.resolved
    } for exc in exceptions]
    
    db.close()
    return result

@mcp.tool()
def fetch_vendor_metrics(vendor_id: str = None) -> list:
    """
    Fetch vendor performance metrics
    """
    db = SessionLocal()
    
    if vendor_id:
        invoices = db.query(Invoice).filter(Invoice.vendor_id == vendor_id).all()
    else:
        invoices = db.query(Invoice).all()
    
    # Group by vendor
    vendor_stats = {}
    for inv in invoices:
        if inv.vendor_id not in vendor_stats:
            vendor_stats[inv.vendor_id] = {
                "vendor_id": inv.vendor_id,
                "total_invoices": 0,
                "blocked_invoices": 0,
                "total_amount": 0,
                "avg_days_overdue": 0,
                "exception_rate": 0
            }
        
        vendor_stats[inv.vendor_id]["total_invoices"] += 1
        vendor_stats[inv.vendor_id]["total_amount"] += inv.amount
        if inv.is_blocked:
            vendor_stats[inv.vendor_id]["blocked_invoices"] += 1
        vendor_stats[inv.vendor_id]["avg_days_overdue"] += inv.days_overdue
    
    for vendor in vendor_stats.values():
        if vendor["total_invoices"] > 0:
            vendor["avg_days_overdue"] = round(vendor["avg_days_overdue"] / vendor["total_invoices"], 1)
            vendor["exception_rate"] = round(vendor["blocked_invoices"] / vendor["total_invoices"] * 100, 1)
    
    db.close()
    return list(vendor_stats.values())

@mcp.tool()
def reset_database() -> dict:
    """
    Reset the database with fresh sample data
    """
    try:
        # Drop all tables
        Base.metadata.drop_all(bind=engine)
        # Recreate tables
        Base.metadata.create_all(bind=engine)
        # Initialize with fresh data
        init_sample_data()
        return {"status": "success", "message": "Database reset with fresh data"}
    except Exception as e:
        return {"status": "error", "message": str(e)}

if __name__ == "__main__":
    mcp.run(transport="streamable-http", port=3000)