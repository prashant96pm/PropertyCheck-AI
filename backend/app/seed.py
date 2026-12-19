"""Seed demo users, organisations and mock parcels. Run: python -m app.seed"""
import random

from sqlalchemy import func, select

from app.connectors.states import STATES
from app.core.security import hash_password, verify_password
from app.db import SessionLocal, ensure_extensions
from app.models import CaseFile, Organization, User
from app.services import analysis
from app.services import records as rs

DEMO_DOMAIN = "@propertycheck.demo"
ADMIN_EMAIL = "admin" + DEMO_DOMAIN


def is_demo_account(email: str | None) -> bool:
    return bool(email) and email.lower().endswith(DEMO_DOMAIN)


def sync_demo_passwords(db) -> int:
    """Apply ADMIN_PASSWORD (demo admin) and DEMO_PASSWORD (the other demo accounts) to an existing
    database, so a password set after the first start still takes effect. Unset values change nothing."""
    from app.core.config import get_settings

    s = get_settings()
    changed = 0
    for u in db.scalars(select(User).where(func.lower(User.email).like("%" + DEMO_DOMAIN))):
        if u.email.lower() == ADMIN_EMAIL:
            want = s.admin_password
        else:
            want = s.demo_password if "demo_password" in s.model_fields_set else None
        if want and not (u.password_hash and verify_password(want, u.password_hash)):
            u.password_hash = hash_password(want)
            changed += 1
    db.commit()
    return changed
VILLAGES = {
    "KA": ["Hebbal", "Yelahanka", "Varthur", "Hoskote"], "MH": ["Wagholi", "Hinjewadi", "Kharadi", "Manjari"], "TN": ["Sholinganallur", "Thoraipakkam", "Perungudi"],
    "TG": ["Kondapur", "Gachibowli", "Madhapur", "Kokapet"], "AP": ["Gajuwaka", "Madhurawada", "Mangalagiri"], "GJ": ["Bopal", "Thaltej", "Gota"],
    "RJ": ["Sanganer", "Jagatpura", "Mansarovar"], "UP": ["Gomti Nagar", "Sector 150", "Jewar"], "MP": ["Kolar Road", "Rau", "Bawadiya Kalan"],
    "HR": ["Sohna", "Wazirabad", "Bhondsi"], "PB": ["Kharar", "Zirakpur", "Mullanpur"], "WB": ["Rajarhat", "New Town", "Joka"],
    "KL": ["Kakkanad", "Edappally", "Kazhakkoottam"], "OD": ["Patia", "Chandaka", "Jatni"], "BR": ["Danapur", "Phulwari", "Bihta"],
    "JH": ["Kanke", "Namkum", "Ormanjhi"], "CG": ["Naya Raipur", "Tatibandh", "Mana"], "UK": ["Sahastradhara", "Raipur", "Doiwala"],
    "HP": ["Dhalli", "Totu", "Mashobra"], "GA": ["Porvorim", "Taleigao", "Verna"], "AS": ["Beltola", "Khanapara", "Hatigaon"], "DL": ["Chhatarpur", "Mehrauli", "Satbari"],
}


def seed(n_parcels: int = 60) -> None:
    from app.core.config import get_settings

    if get_settings().environment == "production":
        print("Refusing to seed demo accounts in production.")
        return
    ensure_extensions()
    db = SessionLocal()
    try:
        if db.scalar(select(func.count(User.id))):
            n = sync_demo_passwords(db)
            print(f"Database already has users; skipping seed. Demo passwords updated: {n}")
            return
        demo_pw = get_settings().demo_password
        admin_pw = get_settings().admin_password or demo_pw
        orgs = {
            "bank": Organization(name="Demo Bank Ltd (sample)", org_type="bank", plan="enterprise", monthly_quota=50000),
            "nbfc": Organization(name="Demo Housing Finance (sample)", org_type="nbfc", plan="business", monthly_quota=10000),
            "legal": Organization(name="Demo Legal Associates (sample)", org_type="legal", plan="business", monthly_quota=5000),
            "government": Organization(name="Demo Revenue Department (sample)", org_type="government", plan="government", monthly_quota=100000),
        }
        db.add_all(orgs.values())
        db.flush()
        users = [
            User(name="Platform Admin", email=ADMIN_EMAIL, role="admin", password_hash=hash_password(admin_pw)),
            User(name="Priya Buyer", email="buyer@propertycheck.demo", role="user", password_hash=hash_password(demo_pw)),
            User(name="Bank Credit Officer", email="bank@propertycheck.demo", role="org_admin", org_id=orgs["bank"].id, password_hash=hash_password(demo_pw)),
            User(name="NBFC Underwriter", email="nbfc@propertycheck.demo", role="org_admin", org_id=orgs["nbfc"].id, password_hash=hash_password(demo_pw)),
            User(name="Advocate Desk", email="legal@propertycheck.demo", role="org_admin", org_id=orgs["legal"].id, password_hash=hash_password(demo_pw)),
            User(name="Revenue Officer", email="gov@propertycheck.demo", role="org_admin", org_id=orgs["government"].id, password_hash=hash_password(demo_pw)),
        ]
        db.add_all(users)
        db.commit()
        rnd = random.Random(42)
        props = []
        states = list(STATES.values())
        for i in range(n_parcels):
            st = states[i % len(states)]
            d = st.districts[rnd.randrange(len(st.districts))]
            q = rs.normalise_query(st.code, d.name, rnd.choice(VILLAGES.get(st.code, ["Ward 1"])), f"{rnd.randint(1, 420)}/{rnd.randint(1, 9)}")
            p = rs.retrieve_property(db, q, users[1].id)
            analysis.run_assessment(db, p, users[1].id, use_ai=False)
            props.append(p)
        for key, kind, uid in (("bank", "loan", 2), ("nbfc", "loan", 3), ("legal", "legal_opinion", 4), ("government", "gov_review", 5)):
            for j, p in enumerate(rnd.sample(props, 12)):
                ra = analysis.latest_assessment(db, p.id)
                db.add(CaseFile(org_id=orgs[key].id, property_id=p.id, kind=kind, reference=f"{key.upper()[:3]}-2026-{j + 1:05d}",
                                applicant_name=p.current_owner, amount_inr=rnd.randint(15, 250) * 100000 if kind == "loan" else None,
                                status=rnd.choice(["under_review", "approved", "on_hold", "rejected", "open"]), risk_grade=ra.grade, assigned_to=users[uid].id))
        db.commit()
        print(f"Seeded {len(users)} users, {len(orgs)} orgs, {len(props)} mock parcels. Demo password: {demo_pw}" + (" (admin uses ADMIN_PASSWORD)" if get_settings().admin_password else ""))
    finally:
        db.close()


if __name__ == "__main__":
    seed()
