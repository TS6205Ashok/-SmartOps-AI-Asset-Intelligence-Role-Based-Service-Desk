"""
data/generate_sample_data.py
Generates synthetic IT asset data for POC testing.
Run once: python data/generate_sample_data.py
"""

import pandas as pd
import numpy as np
from datetime import date, timedelta
import random
import os

random.seed(42)
np.random.seed(42)

ASSET_TYPES = [
    "Computer", "Laptop", "Mouse", "Keyboard", "Printer",
    "AC Unit", "UPS", "Router", "CCTV", "Server"
]

BRANDS = {
    "Computer": ["Dell", "HP", "Lenovo", "Apple"],
    "Laptop": ["Dell", "HP", "Lenovo", "Apple", "Asus"],
    "Mouse": ["Logitech", "Dell", "HP", "Microsoft"],
    "Keyboard": ["Logitech", "Dell", "HP", "Microsoft"],
    "Printer": ["HP", "Canon", "Epson", "Brother"],
    "AC Unit": ["Daikin", "Voltas", "Blue Star", "Carrier"],
    "UPS": ["APC", "Eaton", "Luminous", "Microtek"],
    "Router": ["Cisco", "TP-Link", "Netgear", "D-Link"],
    "CCTV": ["Hikvision", "Dahua", "CP Plus", "Axis"],
    "Server": ["Dell", "HP", "IBM", "Lenovo"],
}

LOCATIONS = [
    "Head Office - Floor 1", "Head Office - Floor 2", "Head Office - Floor 3",
    "Branch A - Mumbai", "Branch B - Delhi", "Branch C - Bengaluru",
    "Data Center", "Server Room", "Reception", "Conference Room"
]

DEPARTMENTS = [
    "IT", "HR", "Finance", "Operations", "Sales",
    "Marketing", "Security", "Admin", "Engineering", "Management"
]

def generate_assets(n=250):
    records = []
    today = date.today()

    for i in range(n):
        asset_type = random.choice(ASSET_TYPES)
        brand = random.choice(BRANDS[asset_type])

        # Purchase date: 1 to 2000 days ago
        days_old = random.randint(30, 2000)
        purchase_date = today - timedelta(days=days_old)

        # Services done: more for older assets
        services_done = max(0, int(days_old / 300) + random.randint(-1, 2))
        services_done = max(0, services_done)

        # Failures: rare for new, possible for old
        failure_probability = min(0.9, days_old / 2500)
        failures = int(np.random.binomial(services_done + 1, failure_probability * 0.3))

        # Last service date
        if services_done > 0:
            days_since_service = random.randint(10, min(days_old, 400))
        else:
            days_since_service = days_old

        last_service_date = today - timedelta(days=days_since_service)
        next_service_due = last_service_date + timedelta(days=random.randint(90, 365))

        # Cost range by type
        cost_range = {
            "Computer": (30000, 80000), "Laptop": (40000, 120000),
            "Mouse": (500, 3000), "Keyboard": (800, 5000),
            "Printer": (8000, 50000), "AC Unit": (25000, 80000),
            "UPS": (5000, 30000), "Router": (3000, 40000),
            "CCTV": (2000, 15000), "Server": (100000, 500000)
        }
        lo, hi = cost_range.get(asset_type, (5000, 50000))
        cost = round(random.uniform(lo, hi), -2)

        asset_id_prefix = {
            "Computer": "PC", "Laptop": "LT", "Mouse": "MS",
            "Keyboard": "KB", "Printer": "PR", "AC Unit": "AC",
            "UPS": "UPS", "Router": "RT", "CCTV": "CC", "Server": "SV"
        }
        prefix = asset_id_prefix.get(asset_type, "AS")
        asset_id = f"{prefix}{str(i+1).zfill(4)}"

        warranty_days = random.choice([365, 730, 1095])
        warranty_expiry = purchase_date + timedelta(days=warranty_days)

        records.append({
            "asset_id": asset_id,
            "asset_type": asset_type,
            "brand": brand,
            "model": f"{brand}-{asset_type[:3].upper()}-{random.randint(100,999)}",
            "serial_number": f"SN{random.randint(100000, 999999)}",
            "location": random.choice(LOCATIONS),
            "department": random.choice(DEPARTMENTS),
            "purchase_date": purchase_date.strftime("%Y-%m-%d"),
            "purchase_cost": cost,
            "warranty_expiry": warranty_expiry.strftime("%Y-%m-%d"),
            "asset_age_days": days_old,
            "services_done": services_done,
            "failures": failures,
            "days_since_last_service": days_since_service,
            "last_service_date": last_service_date.strftime("%Y-%m-%d"),
            "next_service_due": next_service_due.strftime("%Y-%m-%d"),
            "status": random.choices(["Active", "Active", "Active", "Under Repair", "Retired"],
                                     weights=[70, 70, 70, 10, 5])[0],
        })

    return pd.DataFrame(records)


if __name__ == "__main__":
    out_dir = os.path.join(os.path.dirname(__file__), "raw")
    os.makedirs(out_dir, exist_ok=True)
    df = generate_assets(250)
    out_path = os.path.join(out_dir, "sample_assets.csv")
    df.to_csv(out_path, index=False)
    print(f"[OK] Generated {len(df)} asset records -> {out_path}")
    print(df.groupby("asset_type").size().to_string())
