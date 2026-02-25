# Finance Tracker Web

This Flask application tracks user finances and now uses MongoDB for storage.

## Features
- User registration & login
- Track incomes and expenses
- Budgets per category
- Savings goals
- Recurring transactions
- Admin dashboard with PDF export

## MongoDB Integration
Data is persisted to a MongoDB Atlas cluster. The connection string is defined in `app.py` as `MONGO_URI`:

```
mongodb+srv://ps:1234@cluster0.si0a6ee.mongodb.net/?appName=Cluster0
```

You can replace this with your own credentials and database name. The application uses the `finance_tracker` database and the following collections:

- `users`
- `transactions`
- `budgets`
- `goals`
- `recurring`


## Setup

1. Create a Python virtual environment and activate it.

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

2. Install dependencies:

   ```powershell
   pip install -r requirements.txt
   ```

3. (Optional) Update the `MONGO_URI` in `app.py` to point at your own MongoDB cluster.

4. Run the application:

   ```powershell
   flask run
   ```

5. Open `http://localhost:5000` in your browser.

## Notes

- Legacy CSV/JSON files are no longer required and have been removed; data is now stored exclusively in MongoDB.
- The admin username/password remains `admin/admin1234`.

