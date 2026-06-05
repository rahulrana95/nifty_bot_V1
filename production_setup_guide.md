# Nifty 50 Options Bot: Production Setup Guide
This guide outlines the steps to deploy the `nifty_bot.py` script into a production-grade automated environment to trade Nifty 50 weekly options.

---

## Step 1: Database Setup (Supabase)
We use Supabase as our database (PostgreSQL) and model storage.

1.  **Create a Supabase Project:** Go to [supabase.com](https://supabase.com) and create a free project.
2.  **Create Database Tables:** Open the **SQL Editor** in your Supabase dashboard and execute the contents of the schema file:
    *   [schema.sql](file:///usr/local/google/home/rahulranarr/.gemini/jetski/scratch/nifty_data_fetcher/schema.sql)
    This will create the `nifty_data` and `trade_logs` tables.
3.  **Create Storage Bucket:** 
    *   In the Supabase dashboard, navigate to **Storage**.
    *   Create a new **Public** bucket named **`models`** (this is where the script will upload/download the trained machine learning model `model.joblib`).

---

## Step 2: Environment Configuration
Create a file named **`.env`** in the same directory as `nifty_bot.py` and populate it with your credentials:

```env
# Supabase Configuration
SUPABASE_URL=https://your-project-id.supabase.co
SUPABASE_KEY=your-supabase-service-role-key-or-anon-key

# Email Notification Configuration (Resend)
RESEND_API_KEY=re_your_secret_api_key
EMAIL_TO=your-email@example.com
```

> [!WARNING]
> Keep your `.env` file secret. Do not commit it to public version control.

---

## Step 3: Initialization & First Run
Before scheduling automation, you need to populate the database with historical data and train the initial model.

Run these commands inside your virtual environment:

1.  **Initialize Database:**
    Uploads the 18 years of historical Nifty and VIX CSV data to Supabase in bulk.
    ```bash
    python3 nifty_bot.py init-db
    ```
2.  **Train and Upload First Model:**
    Downloads the data from the database, trains the `HistGradientBoosting` model, and uploads the binary to the `models` bucket in Supabase Storage.
    ```bash
    python3 nifty_bot.py retrain
    ```

---

## Step 4: Automation (Cron Jobs Setup)
To run the bot automatically, set up cron jobs on your server.
Open the crontab editor on your Linux server:
```bash
crontab -e
```

Add the following lines (adjusted for your server's timezone. Nifty market runs in Indian Standard Time (IST), which is UTC+5:30. The crontab schedule below assumes the server is on **UTC**):

```text
# 1. Morning Status Check (Mon-Fri at 10:00 AM IST -> 4:30 AM UTC)
30 4 * * 1-5 cd /path/to/your/folder && source venv/bin/activate && python3 nifty_bot.py morning >> logs/morning.log 2>&1

# 2. Afternoon Execution/Stop-Loss Check (Mon-Fri at 3:10 PM IST -> 9:40 AM UTC)
40 9 * * 1-5 cd /path/to/your/folder && source venv/bin/activate && python3 nifty_bot.py afternoon >> logs/afternoon.log 2>&1

# 3. Weekly Model Retraining (Saturday at 9:00 AM IST -> 3:30 AM UTC)
30 3 * * 6 cd /path/to/your/folder && source venv/bin/activate && python3 nifty_bot.py retrain >> logs/retrain.log 2>&1
```

*(Note: Create a `logs` directory inside your folder to store the script outputs).*

---

## Step 5: Cloud Deployment (Alternative: Railway)
If you do not want to maintain a physical server, you can deploy the bot for free (or extremely low cost) on **[Railway](https://railway.app)**.

### 1. Repository Setup
1.  Create a new private repository on GitHub.
2.  Push `nifty_bot.py` and `requirements.txt` to the repository.
    *(You can find [requirements.txt](file:///usr/local/google/home/rahulranarr/.gemini/jetski/scratch/nifty_data_fetcher/requirements.txt) in your workspace)*.

### 2. Deploy to Railway
1.  Log in to Railway and create a **New Project** > **Deploy from GitHub repo**. Select your repository.
2.  Once the service is created, go to the **Variables** tab for the service and add your environment variables:
    *   `SUPABASE_URL`
    *   `SUPABASE_KEY`
    *   `RESEND_API_KEY`
    *   `EMAIL_TO`
3.  Because we need to run three different tasks on different schedules, we will create **three separate services** (all linked to the same GitHub repo) under the same project in Railway:

#### Service 1: Morning Check
*   Go to the service **Settings** > **Deploy** > **Start Command** and set it to:
    ```bash
    python3 nifty_bot.py morning
    ```
*   Set the **Cron Schedule** in Settings to:
    ```text
    30 4 * * 1-5
    ```
    *(This runs at 4:30 AM UTC / 10:00 AM IST, Monday to Friday)*.

#### Service 2: Afternoon Check & Friday Entry
*   Add a new service in the same project, select the same GitHub repo.
*   In the service **Settings** > **Deploy** > **Start Command**, set it to:
    ```bash
    python3 nifty_bot.py afternoon
    ```
*   Set the **Cron Schedule** to:
    ```text
    40 9 * * 1-5
    ```
    *(This runs at 9:40 AM UTC / 3:10 PM IST, Monday to Friday)*.

#### Service 3: Weekly Model Retrain
*   Add a third service, select the same GitHub repo.
*   In the service **Settings** > **Deploy** > **Start Command**, set it to:
    ```bash
    python3 nifty_bot.py retrain
    ```
*   Set the **Cron Schedule** to:
    ```text
    30 3 * * 6
    ```
    *(This runs at 3:30 AM UTC / 9:00 AM IST every Saturday)*.

### 3. Verification & Billing
Since Railway charges only for the exact seconds the CPU is running, and these cron jobs terminate after a few seconds, this deployment is extremely cost-effective (typically costing less than $1/month or fitting within free credits).

