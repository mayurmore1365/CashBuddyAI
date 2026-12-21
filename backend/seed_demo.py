"""Optional demo account seed script for local evaluation.

Creates a clearly labelled demo account ONLY when executed manually:
  Email:    demo@cashbuddy.ai
  Password: DemoPass@123

Never run automatically against production databases.
"""

from datetime import date, timedelta
from decimal import Decimal

from app.core.database import Base, SessionLocal, engine
from app.core.security import hash_password
import app.models  # noqa: F401
from app.models.finance import Budget, FinancialAccount, SavingsGoal, Transaction
from app.models.recurring import Subscription
from app.models.user import User, UserPreference, UserProfile
from app.services.category_service import ensure_default_categories, get_category_by_name_map
from app.services.notification_service import evaluate_user_alerts
from app.services.recurring_service import sync_scheduled_payments
from app.utils.defaults import DEFAULT_ESSENTIAL_CATEGORIES, DEFAULT_HEALTH_SCORE_WEIGHTS

DEMO_EMAIL = "demo@cashbuddy.ai"
DEMO_PASS = "DemoPass@123"


def seed_demo():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        ensure_default_categories(db)
        existing = db.query(User).filter(User.email == DEMO_EMAIL).first()
        if existing:
            print(f"Demo user already exists ({DEMO_EMAIL}). Skipping.")
            return

        user = User(
            full_name="Aarav Sharma (Demo)",
            email=DEMO_EMAIL,
            password_hash=hash_password(DEMO_PASS),
            is_email_verified=True,
            is_active=True,
            onboarding_completed=True,
        )
        db.add(user)
        db.flush()

        db.add(UserProfile(
            user_id=user.id,
            occupation="Software Engineer",
            currency="INR",
            locale="en-IN",
            current_balance=Decimal("84500.00"),
            monthly_income=Decimal("75000.00"),
            income_source="Salary",
            income_frequency="monthly",
            expected_income_day=1,
            monthly_savings_target=Decimal("20000.00"),
            emergency_fund_target=Decimal("150000.00"),
            commitments_json={"rent": 18000, "electricity": 1800, "internet": 999, "mobile": 599},
        ))
        db.add(UserPreference(
            user_id=user.id,
            essential_categories=DEFAULT_ESSENTIAL_CATEGORIES,
            health_score_weights=DEFAULT_HEALTH_SCORE_WEIGHTS,
        ))
        acct = FinancialAccount(
            user_id=user.id,
            name="HDFC Savings (Demo)",
            account_type="bank",
            institution="HDFC Bank",
            last_four="4821",
            opening_balance=Decimal("60000.00"),
            current_balance=Decimal("84500.00"),
            is_default=True,
        )
        db.add(acct)
        db.flush()

        cats_exp = get_category_by_name_map(db, user.id, "expense")
        cats_inc = get_category_by_name_map(db, user.id, "income")
        today = date.today()

        # Seed 3 months of realistic Indian transactions
        def add_tx(days_ago: int, title: str, amt: str, ttype: str, cat_name: str, merchant: str, pm: str = "UPI"):
            cmap = cats_inc if ttype == "income" else cats_exp
            cat = cmap.get(cat_name.lower())
            db.add(Transaction(
                user_id=user.id,
                account_id=acct.id,
                category_id=cat.id if cat else None,
                title=title,
                amount=Decimal(amt),
                transaction_type=ttype,
                transaction_date=today - timedelta(days=days_ago),
                payment_method=pm,
                merchant=merchant,
                description=f"{merchant} - {title}",
                source="manual",
                categorization_source="keyword",
                categorization_confidence=Decimal("0.9200"),
                needs_review=False,
            ))

        for m_offset in (0, 30, 60):
            add_tx(m_offset + 2, "Monthly Salary", "75000.00", "income", "Salary", "TechNova India Pvt Ltd", "Bank Transfer")
            add_tx(m_offset + 3, "Apartment Rent", "18000.00", "expense", "Rent", "NoBroker Rent", "Bank Transfer")
            add_tx(m_offset + 5, "Swiggy Dinner", "540.00", "expense", "Food", "Swiggy", "UPI")
            add_tx(m_offset + 7, "Blinkit Groceries", "1680.00", "expense", "Groceries", "Blinkit", "UPI")
            add_tx(m_offset + 9, "BESCOM Electricity", "1750.00", "expense", "Utilities", "BESCOM", "UPI")
            add_tx(m_offset + 10, "ACT Fibernet", "999.00", "expense", "Utilities", "ACT Fibernet", "UPI AutoPay")
            add_tx(m_offset + 11, "Uber Commute", "420.00", "expense", "Transportation", "Uber", "UPI")
            add_tx(m_offset + 13, "Netflix Subscription", "649.00", "expense", "Subscriptions", "Netflix", "Card")
            add_tx(m_offset + 14, "Spotify Premium", "119.00", "expense", "Subscriptions", "Spotify", "UPI AutoPay")
            add_tx(m_offset + 16, "Zomato Lunch", "485.00", "expense", "Food", "Zomato", "UPI")
            add_tx(m_offset + 18, "Amazon Order", "2399.00", "expense", "Shopping", "Amazon India", "Card")
            add_tx(m_offset + 20, "Metro Pass", "800.00", "expense", "Transportation", "Bangalore Metro", "UPI")
            add_tx(m_offset + 22, "DMart Monthly Ration", "3450.00", "expense", "Groceries", "DMart", "Card")

        add_tx(1, "Freelance UI Review", "8500.00", "income", "Freelance", "DesignStudio", "Bank Transfer")
        add_tx(1, "Swiggy Weekend Biryani", "720.00", "expense", "Food", "Swiggy", "UPI")
        add_tx(4, "PVR Movie Tickets", "950.00", "expense", "Entertainment", "BookMyShow", "UPI")

        # Budgets for current month
        budget_specs = [
            ("Food", "5000.00", False),
            ("Groceries", "7000.00", True),
            ("Transportation", "3000.00", True),
            ("Shopping", "4000.00", False),
            ("Entertainment", "2000.00", False),
        ]
        for cname, amt, ess in budget_specs:
            cat = cats_exp.get(cname.lower())
            if cat:
                db.add(Budget(
                    user_id=user.id,
                    category_id=cat.id,
                    month=today.month,
                    year=today.year,
                    amount=Decimal(amt),
                    is_essential=ess,
                ))

        # Savings goals
        db.add(SavingsGoal(
            user_id=user.id,
            name="Emergency Fund",
            target_amount=Decimal("150000.00"),
            current_amount=Decimal("68000.00"),
            target_date=today + timedelta(days=210),
            priority="high",
            description="6 months of essential living expenses.",
        ))
        db.add(SavingsGoal(
            user_id=user.id,
            name="New Laptop",
            target_amount=Decimal("85000.00"),
            current_amount=Decimal("32000.00"),
            target_date=today + timedelta(days=150),
            priority="medium",
            description="Workstation upgrade for development.",
        ))

        # Active subscriptions
        subs_spec = [
            ("Netflix Standard", "Netflix", "649.00", "monthly", 4, "Subscriptions", False),
            ("Spotify Premium", "Spotify", "119.00", "monthly", 6, "Subscriptions", False),
            ("ACT Fibernet Broadband", "ACT Fibernet", "999.00", "monthly", 10, "Utilities", True),
            ("Apartment Rent", "NoBroker Rent", "18000.00", "monthly", 18, "Rent", True),
        ]
        for name, merch, amt, freq, in_days, cname, ess in subs_spec:
            cat = cats_exp.get(cname.lower())
            db.add(Subscription(
                user_id=user.id,
                category_id=cat.id if cat else None,
                name=name,
                merchant=merch,
                amount=Decimal(amt),
                frequency=freq,
                next_due_date=today + timedelta(days=in_days),
                status="active",
                is_essential=ess,
            ))

        db.commit()
        sync_scheduled_payments(db, user.id)
        evaluate_user_alerts(db, user.id)
        print(f"Seeded demo account successfully! Email: {DEMO_EMAIL} | Password: {DEMO_PASS}")
    finally:
        db.close()


if __name__ == "__main__":
    seed_demo()
