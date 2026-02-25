from flask import Flask, render_template, request, redirect, session, jsonify, send_file
import os
import json
from datetime import datetime, timedelta
from io import BytesIO
from reportlab.pdfgen import canvas

# MongoDB client
from pymongo import MongoClient

# connection string should be protected in real apps
MONGO_URI = "mongodb+srv://ps:1234@cluster0.si0a6ee.mongodb.net/?appName=Cluster0"
client = MongoClient(MONGO_URI)
db = client["finance_tracker"]

# allowed categories for each type
INCOME_CATEGORIES = ["Salary","Interest","Investment","Other"]
EXPENSE_CATEGORIES = ["Food","Transport","Rent","Utilities","Entertainment","School/Tuition","Other"]

app = Flask(__name__)
app.secret_key = "supersecretkey"

# file constants kept for backward compatibility but we'll use MongoDB collections
USER_FILE = "users.csv"  # legacy
DATA_FOLDER = "data"    # legacy
# persistent collections in Mongo
#   users, transactions, budgets, goals, recurring

os.makedirs(DATA_FOLDER, exist_ok=True)

# ------------------ Utility Functions ------------------

def load_budgets():
    # default set used if no budgets stored yet
    default_budgets = {
        "Food": 25000,
        "Transport": 15000,
        "Rent": 60000,
        "Utilities": 10000,
        "Entertainment": 8000,
        "School/Tuition": 20000,
        "Other": 10000
    }
    doc = db.budgets.find_one({"_id": "default"})
    if doc and "data" in doc:
        return doc["data"]
    return default_budgets

def load_user_budget(username):
    doc = db.budgets.find_one({"user": username})
    if doc and "data" in doc:
        return doc["data"]
    return load_budgets()

def save_user_budget(username, budget_data):
    db.budgets.update_one({"user": username}, {"$set": {"data": budget_data}}, upsert=True)

def load_goals():
    doc = db.goals.find_one({"_id": "goals"})
    if doc and "data" in doc:
        return doc["data"]
    return {}

def save_goals(goals):
    db.goals.update_one({"_id": "goals"}, {"$set": {"data": goals}}, upsert=True)

def load_recurring():
    doc = db.recurring.find_one({"_id": "recurring"})
    if doc and "data" in doc:
        return doc["data"]
    return {}

def save_recurring(recurring):
    db.recurring.update_one({"_id": "recurring"}, {"$set": {"data": recurring}}, upsert=True)

def apply_recurring_transactions():
    recurring = load_recurring()
    today = datetime.now().strftime("%Y-%m-%d")
    updated = False
    for user, items in recurring.items():
        for i, t in enumerate(items):
            if "last_applied" not in t:
                t["last_applied"] = today
                updated = True
            if "frequency_days" not in t:
                t["frequency_days"] = 30
                updated = True
            last_date = datetime.strptime(t["last_applied"], "%Y-%m-%d")
            next_date = last_date + timedelta(days=int(t["frequency_days"]))
            if datetime.now() >= next_date:
                amt = float(t["amount"])
                if t["type"] == "Expense":
                    amt = -abs(amt)
                else:
                    amt = abs(amt)
                db.transactions.insert_one({
                    "user": user,
                    "Date": today,
                    "Type": t["type"],
                    "Category": t["category"],
                    "Amount": amt,
                    "Description": t.get("description", "")
                })
                recurring[user][i]["last_applied"] = today
                updated = True
    if updated:
        save_recurring(recurring)

# ------------------ Routes ------------------

@app.route("/")
def home():
    return render_template("home.html")

# --------------- REGISTER ---------------
@app.route("/register", methods=["GET","POST"])
def register():
    if request.method=="POST":
        username = request.form["username"]
        password = request.form["password"]
        # insert into MongoDB
        db.users.insert_one({"username": username, "password": password})
        return redirect("/login")
    return render_template("register.html")

# --------------- LOGIN ---------------
@app.route("/login", methods=["GET","POST"])
def login():
    if request.method=="POST":
        username = request.form["username"]
        password = request.form["password"]
        # Admin login
        if username=="admin" and password=="admin1234":
            session["user"]="admin"
            return redirect("/admin_dashboard")
        user = db.users.find_one({"username": username, "password": password})
        if user:
            session["user"] = username
            return redirect("/dashboard")
        return "Invalid credentials"
    return render_template("login.html")

# --------------- DASHBOARD ---------------
@app.route("/dashboard")
def dashboard():
    if "user" not in session or session["user"]=="admin":
        return redirect("/login")
    user = session["user"]
    apply_recurring_transactions()
    # load transactions from MongoDB
    transactions = list(db.transactions.find({"user": user}))
    income = 0
    expense = 0
    for t in transactions:
        amt = float(t.get("Amount", 0))
        if amt > 0:
            income += amt
        else:
            expense += abs(amt)
    net = income - expense

    # Budgets
    budgets = load_user_budget(user)
    expenses={}
    for cat in budgets.keys():
        spent = sum(float(t["Amount"]) for t in transactions if t["Category"].lower()==cat.lower() and float(t["Amount"])<0)
        expenses[cat]=abs(spent)

    # Expense insights
    total_expenses = sum(expenses.values())
    insights = {cat:(expenses[cat]/total_expenses*100 if total_expenses>0 else 0) for cat in expenses}

    # Savings goal
    goals = load_goals()
    user_goal = goals.get(user)

    return render_template("dashboard.html", user=user, income=income, expense=expense, net=net,
                           budgets=budgets, expenses=expenses, insights=insights, goal=user_goal)

# --------------- UPDATE USER BUDGET ---------------
@app.route("/update_budget", methods=["POST"])
def update_budget():
    if "user" not in session or session["user"]=="admin":
        return redirect("/login")
    username = session["user"]
    user_budget = load_user_budget(username)
    for category in user_budget.keys():
        new_amount = request.form.get(category)
        if new_amount:
            try:
                user_budget[category] = float(new_amount)
            except:
                pass
    save_user_budget(username, user_budget)
    return redirect("/dashboard")

# --------------- ADD TRANSACTION ---------------
@app.route("/add", methods=["POST"])
def add_transaction():
    if "user" not in session or session["user"]=="admin":
        return redirect("/login")
    username=session["user"]
    # insert transaction into MongoDB
    date = datetime.now().strftime("%Y-%m-%d")
    t_type = request.form["type"]
    category = request.form["category"]
    amount = float(request.form["amount"])
    desc = request.form.get("description", "")
    # validate category
    if t_type == "Expense" and category not in EXPENSE_CATEGORIES:
        return "Invalid category for expense", 400
    if t_type == "Income" and category not in INCOME_CATEGORIES:
        return "Invalid category for income", 400
    if t_type == "Expense":
        amount = -abs(amount)
    else:
        amount = abs(amount)
    db.transactions.insert_one({
        "user": username,
        "Date": date,
        "Type": t_type,
        "Category": category,
        "Amount": amount,
        "Description": desc
    })
    return redirect("/dashboard")

# --------------- CREATE SAVINGS GOAL ---------------
@app.route("/create_goal", methods=["POST"])
def create_goal():
    if "user" not in session or session["user"]=="admin":
        return redirect("/login")
    user = session["user"]
    goal_name = request.form["goal_name"]
    target_amount = float(request.form["target_amount"])
    goals=load_goals()
    goals[user]={"goal_name":goal_name,"target":target_amount,"saved":0}
    save_goals(goals)
    return redirect("/dashboard")

# --------------- ADD SAVINGS ---------------
@app.route("/add_savings", methods=["POST"])
def add_savings():
    if "user" not in session or session["user"]=="admin":
        return redirect("/login")
    user = session["user"]
    amount=float(request.form["amount"])
    goals=load_goals()
    if user in goals:
        goals[user]["saved"]+=amount
        save_goals(goals)
    return redirect("/dashboard")

# --------------- RECURRING TRANSACTION ---------------
@app.route("/recurring", methods=["POST"])
def recurring_transaction():
    if "user" not in session or session["user"]=="admin":
        return redirect("/login")
    user = session["user"]
    r_type=request.form["type"]
    category=request.form["category"]
    amount=float(request.form["amount"])
    desc=request.form.get("description","")
    freq_days=int(request.form["frequency_days"])
    # validate category
    if r_type == "Expense" and category not in EXPENSE_CATEGORIES:
        return "Invalid category for expense", 400
    if r_type == "Income" and category not in INCOME_CATEGORIES:
        return "Invalid category for income", 400
    recurring=load_recurring()
    if user not in recurring:
        recurring[user]=[]
    recurring[user].append({
        "type":r_type,"category":category,"amount":amount,
        "description":desc,"frequency_days":freq_days,
        "last_applied": datetime.now().strftime("%Y-%m-%d")
    })
    save_recurring(recurring)
    return redirect("/dashboard")

# --------------- HISTORY ---------------
@app.route("/history")
def history():
    if "user" not in session or session["user"]=="admin":
        return redirect("/login")
    user=session["user"]
    # fetch from MongoDB
    transactions = list(db.transactions.find({"user": user}))
    return render_template("history.html", transactions=transactions)

# --------------- EDIT TRANSACTION ---------------
@app.route("/edit/<int:index>", methods=["GET","POST"])
def edit_transaction(index):
    if "user" not in session or session["user"]=="admin":
        return redirect("/login")
    user=session["user"]
    
    if request.method=="GET":
        # load all transactions for user
        transactions = list(db.transactions.find({"user": user}))
        if index < len(transactions):
            return render_template("edit.html", transaction=list(transactions[index].values()), index=index)
        return redirect("/history")
    
    elif request.method=="POST":
        # load all transactions and adjust selected one
        transactions = list(db.transactions.find({"user": user}))
        if index < len(transactions):
            doc = transactions[index]
            updated = {
                "Date": request.form["date"],
                "Type": request.form["type"],
                "Category": request.form["category"],
                "Amount": request.form["amount"],
                "Description": request.form.get("description", "")
            }
            amt = float(updated["Amount"])
            if updated["Type"] == "Expense":
                amt = -abs(amt)
            else:
                amt = abs(amt)
            updated["Amount"] = amt
            db.transactions.update_one({"_id": doc["_id"]}, {"$set": updated})
        return redirect("/history")

# --------------- ADMIN DASHBOARD ---------------
@app.route("/admin_dashboard")
def admin_dashboard():
    if "user" not in session or session["user"]!="admin":
        return redirect("/login")
    users = [u["username"] for u in db.users.find({})]
    csv_rows = []
    for u in db.users.find({}):
        csv_rows.append([u.get("username"), u.get("password")])
    return render_template("admin_dashboard.html", users=users, csv_rows=csv_rows)

# --------------- LOGOUT ---------------
@app.route("/logout")
def logout():
    session.pop("user",None)
    return redirect("/login")

# --------------- EXPORT PDF USERS (ADMIN) ---------------
@app.route("/admin_export_pdf")
def admin_export_pdf():
    if "user" not in session or session["user"]!="admin":
        return redirect("/login")
    buffer = BytesIO()
    c = canvas.Canvas(buffer)
    y=800
    c.setFont("Helvetica-Bold", 16)
    c.drawString(200,y,"All Users Report")
    y-=40
    for u in db.users.find({}):
        c.setFont("Helvetica",12)
        c.drawString(100,y,f"Username: {u.get('username')}   Password: {u.get('password')}")
        y-=20
        if y<50:
            c.showPage()
            y=800
    c.save()
    buffer.seek(0)
    return send_file(buffer, as_attachment=True, download_name="users_report.pdf", mimetype="application/pdf")

# ---------------- RUN ------------------
if __name__=="__main__":
    app.run(debug=True)