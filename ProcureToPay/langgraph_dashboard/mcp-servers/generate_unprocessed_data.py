# langgraph_dashboard/mcp-servers/generate_unprocessed_data.py
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from datetime import datetime, timedelta
import random
from pathlib import Path
import sys

# FIX: Use absolute path to database
SCRIPT_DIR = Path(__file__).resolve().parent
DATABASE_PATH = SCRIPT_DIR / "p2p_data.db"
DATABASE_URL = f"sqlite:///{DATABASE_PATH}"

print(f"📁 Looking for database at: {DATABASE_PATH}")
print(f"📁 Database exists: {DATABASE_PATH.exists()}")

if not DATABASE_PATH.exists():
    print("\n❌ ERROR: Database not found!")
    print("👉 You must run 'python fetch_data_server.py' first to create the database")
    print("👉 Then run this script to generate unprocessed invoices\n")
    sys.exit(1)

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

from fetch_data_server import PurchaseOrder, GoodsReceipt, Invoice, ExceptionLog, Base

def generate_unprocessed_invoices(count=20):
    """
    Generate fresh unprocessed invoices for analysis
    """
    db = SessionLocal()
    
    vendors = ["VEN_001", "VEN_002", "VEN_003", "VEN_004", "VEN_005"]
    
    print(f"\n🔄 Generating {count} unprocessed invoices for analysis...")
    
    # Get the highest existing IDs
    last_invoice = db.query(Invoice).order_by(Invoice.id.desc()).first()
    start_id = last_invoice.id + 1 if last_invoice else 1
    last_po = db.query(PurchaseOrder).order_by(PurchaseOrder.id.desc()).first()
    po_start = last_po.id + 1 if last_po else 1
    last_gr = db.query(GoodsReceipt).order_by(GoodsReceipt.id.desc()).first()
    gr_start = last_gr.id + 1 if last_gr else 1
    
    for i in range(count):
        invoice_id = start_id + i
        po_id = po_start + i
        gr_id = gr_start + i
        
        # Create PO
        po_date = datetime.now() - timedelta(days=random.randint(10, 60))
        approved_date = po_date + timedelta(days=random.randint(1, 7))
        
        po_amount = round(random.uniform(5000, 100000), 2)
        po_quantity = random.randint(10, 300)
        
        po = PurchaseOrder(
            po_number=f"PO_{1000 + po_id}",
            vendor_id=random.choice(vendors),
            amount=po_amount,
            quantity=po_quantity,
            status="approved",
            created_date=po_date,
            approved_date=approved_date,
            days_to_approve=(approved_date - po_date).days
        )
        db.add(po)
        
        # Create GR
        gr_date = approved_date + timedelta(days=random.randint(3, 15))
        damaged = random.randint(0, int(po_quantity * 0.05))
        
        gr = GoodsReceipt(
            gr_number=f"GR_{2000 + gr_id}",
            po_number=po.po_number,
            received_quantity=po_quantity - damaged,
            damaged_quantity=damaged,
            received_date=gr_date,
            days_since_po=(gr_date - po_date).days
        )
        db.add(gr)
        
        # Create UNPROCESSED Invoice with anomalies
        invoice_date = gr_date + timedelta(days=random.randint(1, 10))
        due_date = invoice_date + timedelta(days=30)
        
        invoice_amount = po_amount
        has_anomaly = random.random() < 0.7  # 70% chance of anomaly
        
        anomaly_types = []
        
        if has_anomaly:
            anomaly_type = random.choice([
                'amount_mismatch',
                'quantity_issue', 
                'payment_delay',
                'duplicate_risk',
                'tax_error'
            ])
            
            if anomaly_type == 'amount_mismatch':
                invoice_amount *= random.uniform(0.85, 1.25)
                anomaly_types.append('amount_mismatch')
            
            elif anomaly_type == 'quantity_issue':
                anomaly_types.append('po_gr_mismatch')
            
            elif anomaly_type == 'payment_delay':
                invoice_date = invoice_date - timedelta(days=random.randint(35, 80))
                due_date = invoice_date + timedelta(days=30)
                anomaly_types.append('payment_delay')
            
            elif anomaly_type == 'duplicate_risk':
                anomaly_types.append('duplicate_invoice')
            
            elif anomaly_type == 'tax_error':
                anomaly_types.append('tax_calculation_error')
        
        days_overdue = max(0, (datetime.now() - due_date).days) if datetime.now() > due_date else 0
        
        inv = Invoice(
            invoice_number=f"INV_{3000 + invoice_id}",
            po_number=po.po_number,
            vendor_id=po.vendor_id,
            amount=round(invoice_amount, 2),
            tax_amount=round(invoice_amount * 0.18, 2),
            invoice_date=invoice_date,
            due_date=due_date,
            payment_date=None,
            status="pending",  # ← THIS IS THE KEY
            days_overdue=days_overdue,
            is_blocked=False
        )
        db.add(inv)
        
        # Add exception logs for anomalies
        if has_anomaly:
            for anomaly_type in anomaly_types:
                severity = random.choice(['high', 'high', 'medium', 'low'])
                
                descriptions = {
                    'amount_mismatch': f"Invoice amount ${invoice_amount:.2f} differs from PO amount ${po_amount:.2f}",
                    'po_gr_mismatch': f"GR quantity {gr.received_quantity} differs from PO quantity {po_quantity}",
                    'payment_delay': f"Invoice is {days_overdue} days overdue",
                    'duplicate_invoice': f"Potential duplicate invoice for PO {po.po_number}",
                    'tax_calculation_error': f"Tax calculation discrepancy detected"
                }
                
                exc = ExceptionLog(
                    invoice_number=inv.invoice_number,
                    exception_type=anomaly_type,
                    severity=severity,
                    description=descriptions.get(anomaly_type, f"Anomaly detected"),
                    detected_date=datetime.now() - timedelta(days=random.randint(1, 5)),
                    resolved=False
                )
                db.add(exc)
    
    db.commit()
    
    # Verify what we created
    unprocessed_count = db.query(Invoice).filter(Invoice.status == "pending").count()
    total_invoices = db.query(Invoice).count()
    
    print(f"✅ Generated {count} new unprocessed invoices")
    print(f"📊 Total unprocessed invoices: {unprocessed_count}")
    print(f"📊 Total invoices in database: {total_invoices}")
    
    # Show sample
    samples = db.query(Invoice).filter(Invoice.status == "pending").limit(5).all()
    print(f"\n📋 Sample unprocessed invoices:")
    for inv in samples:
        print(f"   • {inv.invoice_number} | {inv.vendor_id} | ${inv.amount:,.2f} | {inv.days_overdue} days overdue")
    
    db.close()


if __name__ == "__main__":
    print("\n" + "="*70)
    print("🔄 GENERATING UNPROCESSED INVOICES")
    print("="*70)
    
    generate_unprocessed_invoices(count=20)
    
    print("\n" + "="*70)
    print("✅ DATA READY FOR ANALYSIS!")
    print("="*70 + "\n")