from flask_sqlalchemy import SQLAlchemy
from datetime import date
from sqlalchemy.sql import func

db = SQLAlchemy()

class Vehicle(db.Model):
    __tablename__ = "vehicles"

    id = db.Column(db.Integer, primary_key=True)
    make = db.Column(db.String(80), nullable=False)
    model = db.Column(db.String(120), nullable=False)
    year = db.Column(db.Integer, nullable=True)
    nickname = db.Column(db.String(120), nullable=True)

    created_at = db.Column(db.DateTime(timezone=True), nullable=False, server_default=func.now())
    
    maintenance_items = db.relationship(
        "MaintenanceItem",
        backref="vehicle",
        cascade="all, delete-orphan",
        lazy=True
    )

    def to_dict(self):
        return {
            "id": self.id,
            "make": self.make,
            "model": self.model,
            "year": self.year,
            "nickname": self.nickname,
        }

class MaintenanceItem(db.Model):
    __tablename__ = "maintenance_items"

    id = db.Column(db.Integer, primary_key=True)
    vehicle_id = db.Column(db.Integer, db.ForeignKey("vehicles.id"), nullable=False)

    title = db.Column(db.String(120), nullable=False)  # e.g., "Oil change"
    interval_miles = db.Column(db.Integer, nullable=True)  # e.g., 5000
    last_miles = db.Column(db.Integer, nullable=True)      # e.g., 42300
    interval_days = db.Column(db.Integer, nullable=True)   # e.g., 180
    last_date = db.Column(db.Date, nullable=True)          # e.g., 2025-12-01

    notes = db.Column(db.Text, nullable=True)

    def to_dict(self):
        return {
            "id": self.id,
            "vehicle_id": self.vehicle_id,
            "title": self.title,
            "interval_miles": self.interval_miles,
            "last_miles": self.last_miles,
            "interval_days": self.interval_days,
            "last_date": self.last_date.isoformat() if self.last_date else None,
            "notes": self.notes,
        }

def compute_next_due(item: MaintenanceItem):
    """
    Returns dict with:
      - due_miles (int|None)
      - due_date (date|None)
      - status ("ok" | "due_soon" | "overdue" | "unknown")
    Basic heuristics:
      - mileage: due at last_miles + interval_miles
      - date: due at last_date + interval_days
      - status is worst of the available signals
    """
    from datetime import timedelta, date as date_cls

    due_miles = None
    due_date = None

    if item.interval_miles is not None and item.last_miles is not None:
        due_miles = item.last_miles + item.interval_miles

    if item.interval_days is not None and item.last_date is not None:
        due_date = item.last_date + timedelta(days=item.interval_days)

    today = date_cls.today()

    # Determine status
    status = "unknown"
    statuses = []

    # Mileage logic (can’t be overdue without knowing current odometer; treat as unknown)
    if due_miles is not None:
        statuses.append("ok")

    # Date logic
    if due_date is not None:
        if today > due_date:
            statuses.append("overdue")
        elif (due_date - today).days <= 14:
            statuses.append("due_soon")
        else:
            statuses.append("ok")

    # Worst-case severity ordering
    order = {"overdue": 3, "due_soon": 2, "ok": 1, "unknown": 0}
    if statuses:
        status = max(statuses, key=lambda s: order[s])

    return {"due_miles": due_miles, "due_date": due_date, "status": status}
