"""Default categories, merchant keyword rules, and health score configuration."""

DEFAULT_CATEGORIES = [
    # Income
    {"name": "Salary", "type": "income", "icon": "briefcase", "color": "#10b981", "is_essential": False},
    {"name": "Freelance", "type": "income", "icon": "laptop", "color": "#059669", "is_essential": False},
    {"name": "Business", "type": "income", "icon": "building-2", "color": "#0d9488", "is_essential": False},
    {"name": "Investments", "type": "income", "icon": "trending-up", "color": "#0284c7", "is_essential": False},
    {"name": "Gifts", "type": "income", "icon": "gift", "color": "#6366f1", "is_essential": False},
    {"name": "Other Income", "type": "income", "icon": "wallet", "color": "#64748b", "is_essential": False},
    # Expenses
    {"name": "Food", "type": "expense", "icon": "utensils", "color": "#f97316", "is_essential": False},
    {"name": "Groceries", "type": "expense", "icon": "shopping-basket", "color": "#84cc16", "is_essential": True},
    {"name": "Transportation", "type": "expense", "icon": "car", "color": "#0ea5e9", "is_essential": True},
    {"name": "Shopping", "type": "expense", "icon": "shopping-bag", "color": "#a855f7", "is_essential": False},
    {"name": "Entertainment", "type": "expense", "icon": "clapperboard", "color": "#ec4899", "is_essential": False},
    {"name": "Rent", "type": "expense", "icon": "home", "color": "#1e3a8a", "is_essential": True},
    {"name": "Education", "type": "expense", "icon": "graduation-cap", "color": "#2563eb", "is_essential": True},
    {"name": "Healthcare", "type": "expense", "icon": "heart-pulse", "color": "#ef4444", "is_essential": True},
    {"name": "Utilities", "type": "expense", "icon": "zap", "color": "#eab308", "is_essential": True},
    {"name": "Subscriptions", "type": "expense", "icon": "repeat", "color": "#8b5cf6", "is_essential": False},
    {"name": "Travel", "type": "expense", "icon": "plane", "color": "#06b6d4", "is_essential": False},
    {"name": "Personal Care", "type": "expense", "icon": "sparkles", "color": "#f43f5e", "is_essential": False},
    {"name": "EMI and Loans", "type": "expense", "icon": "landmark", "color": "#dc2626", "is_essential": True},
    {"name": "Other Expenses", "type": "expense", "icon": "tag", "color": "#64748b", "is_essential": False},
]

# Layer 1: Deterministic Indian & global merchant keyword matching
MERCHANT_KEYWORDS = {
    "Food": [
        "swiggy", "zomato", "dominos", "mcdonald", "kfc", "burger king", "starbucks",
        "cafe", "restaurant", "dine", "biryani", "bakery", "chai", "pizza", "subway",
        "haldiram", "barbeque", "eatclub", "box8", "behrouz", "bakers", "sweet", "dhaba",
        "canteen", "kitchen", "foods", "coffee",
    ],
    "Groceries": [
        "blinkit", "zepto", "instamart", "bigbasket", "dmart", "d-mart", "reliance smart",
        "jiomart", "more retail", "spencer", "grocery", "supermarket", "kirana", "dairy",
        "nature basket", "licious", "milk", "vegetable",
    ],
    "Transportation": [
        "uber", "ola", "rapido", "namma yatri", "metro", "irctc", "petrol", "diesel",
        "hpcl", "bpcl", "indian oil", "iocl", "fastag", "toll", "parking", "fuel",
        "redbus", "auto", "cab", "bharat petroleum", "hindustan petroleum", "shell ",
        "fuel station", "pump", "bmtc", "best bus", "dmrc",
    ],
    "Shopping": [
        "amazon", "flipkart", "myntra", "ajio", "meesho", "nykaa", "tata cliq",
        "croma", "reliance digital", "decathlon", "ikea", "zara", "h&m", "uniqlo",
        "apple store", "westside", "pantaloons", "lifestyle", "mall",
    ],
    "Entertainment": [
        "bookmyshow", "pvr", "inox", "cinema", "movie", "concert", "bowling",
        "gaming", "steam", "playstation", "xbox", "event",
    ],
    "Rent": [
        "rent", "nobroker", "housing", "landlord", "pg ", "hostel", "maintenance", "lease",
    ],
    "Education": [
        "tuition", "college", "university", "school", "coursera", "udemy", "upgrad",
        "byju", "unacademy", "physics wallah", "exam fee", "books", "stationery", "aws cert",
    ],
    "Healthcare": [
        "apollo", "pharmeasy", "1mg", "tata 1mg", "netmeds", "medplus", "hospital",
        "clinic", "pharmacy", "doctor", "diagnostic", "pathology", "dentist", "health",
        "cult.fit", "gym",
    ],
    "Utilities": [
        "electricity", "bescom", "mahadiscom", "tata power", "adani electricity",
        "water bill", "gas bill", "indane", "hp gas", "bharat gas", "broadband",
        "airtel", "jio", "vi ", "vodafone", "act fibernet", "hathway", "bsnl",
        "recharge", "postpaid", "wifi", "internet", "mobile bill", "dth", "tata play",
    ],
    "Subscriptions": [
        "netflix", "spotify", "amazon prime", "prime video", "hotstar", "disney+",
        "youtube premium", "apple music", "icloud", "google one", "chatgpt", "openai",
        "notion", "github", "adobe", "microsoft 365", "linkedin premium", "sonyliv",
        "zee5", "jiocinema", "subscription", "autopay",
    ],
    "Travel": [
        "makemytrip", "mmt", "goibibo", "cleartrip", "yatra", "indigo", "air india",
        "vistara", "akasa", "spicejet", "airbnb", "oyo", "hotel", "resort", "booking.com",
        "flight", "train",
    ],
    "Personal Care": [
        "salon", "urban company", "spa", "barber", "cosmetics", "skincare", "sephora",
        "mamaearth", "plum", "parlour",
    ],
    "EMI and Loans": [
        "emi", "loan", "bajaj finserv", "hdfc loan", "icici loan", "sbi loan", "kotak loan",
        "credit card bill", "cred ", "repayment", "mortgage", "insurance", "lic", "policybazaar",
    ],
    "Salary": [
        "salary", "payroll", "neft salary", "stipend", "wages", "bonus", "incentive",
    ],
    "Freelance": [
        "freelance", "consulting", "retainer", "client payment", "upwork", "fiverr",
        "razorpay payout", "stripe payout", "invoice",
    ],
    "Investments": [
        "dividend", "interest credited", "int.pd", "mutual fund redemption", "fd maturity",
        "zerodha", "groww", "upstox", "kuvera", "coin",
    ],
    "Other Income": [
        "refund", "cashback", "reimbursement", "reward",
    ],
}

DEFAULT_HEALTH_SCORE_WEIGHTS = {
    "savings_rate": 25,
    "budget_discipline": 20,
    "expense_stability": 15,
    "recurring_burden": 15,
    "cash_flow_stability": 15,
    "emergency_savings": 10,
}

DEFAULT_ESSENTIAL_CATEGORIES = [
    "Rent", "Groceries", "Transportation", "Education", "Healthcare", "Utilities", "EMI and Loans"
]
