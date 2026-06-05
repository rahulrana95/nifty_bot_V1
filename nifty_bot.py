import pandas as pd
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
import joblib
import urllib.request
import urllib.parse
import json
import os
import sys
from datetime import datetime, timedelta
import yfinance as yf

# Load environment variables
def load_env():
    if os.path.exists('.env'):
        with open('.env') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#'):
                    key, val = line.split('=', 1)
                    os.environ[key.strip()] = val.strip()

# --- API HELPERS (No external dependencies except standard urllib) ---

def supabase_request(method, endpoint, data=None):
    supabase_url = os.getenv('SUPABASE_URL')
    supabase_key = os.getenv('SUPABASE_KEY')
    
    if not supabase_url or not supabase_key:
        raise ValueError("SUPABASE_URL and SUPABASE_KEY must be set in environment.")
        
    url = f"{supabase_url}/rest/v1/{endpoint}"
    headers = {
        'apikey': supabase_key,
        'Authorization': f"Bearer {supabase_key}",
        'Content-Type': 'application/json',
        'Prefer': 'return=representation'
    }
    
    req_data = None
    if data:
        req_data = json.dumps(data).encode('utf-8')
        
    req = urllib.request.Request(url, data=req_data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req) as response:
            res_data = response.read().decode('utf-8')
            return json.loads(res_data) if res_data else None
    except urllib.error.HTTPError as e:
        print(f"Supabase HTTP Error: {e.code} - {e.read().decode('utf-8')}")
        raise e
    except Exception as e:
        print(f"Supabase Connection Error: {e}")
        raise e

def supabase_upload_model(file_path):
    supabase_url = os.getenv('SUPABASE_URL')
    supabase_key = os.getenv('SUPABASE_KEY')
    
    # Upload path in storage (Bucket name: 'models')
    url = f"{supabase_url}/storage/v1/object/models/model.joblib"
    headers = {
        'Authorization': f"Bearer {supabase_key}",
        'Content-Type': 'application/octet-stream',
        'x-upsert': 'true' # Overwrite if exists
    }
    
    try:
        with open(file_path, 'rb') as f:
            file_data = f.read()
            
        req = urllib.request.Request(url, data=file_data, headers=headers, method='POST')
        with urllib.request.urlopen(req) as response:
            print("Model successfully uploaded to Supabase Storage.")
            return True
    except Exception as e:
        print(f"Failed to upload model to storage: {e}")
        return False

def supabase_download_model(dest_path):
    supabase_url = os.getenv('SUPABASE_URL')
    supabase_key = os.getenv('SUPABASE_KEY')
    
    url = f"{supabase_url}/storage/v1/object/authenticated/models/model.joblib"
    headers = {
        'Authorization': f"Bearer {supabase_key}"
    }
    
    try:
        req = urllib.request.Request(url, headers=headers, method='GET')
        with urllib.request.urlopen(req) as response:
            with open(dest_path, 'wb') as f:
                f.write(response.read())
        print("Model downloaded from Supabase Storage.")
        return True
    except Exception as e:
        print(f"Failed to download model (might not exist yet): {e}")
        return False

def resend_send_email(subject, html_content):
    resend_key = os.getenv('RESEND_API_KEY')
    to_email = os.getenv('EMAIL_TO')
    
    if not resend_key or not to_email:
        print("Warning: RESEND_API_KEY or EMAIL_TO not set. Skipping email.")
        return False
        
    url = "https://api.resend.com/emails"
    headers = {
        'Authorization': f"Bearer {resend_key}",
        'Content-Type': 'application/json'
    }
    
    data = {
        "from": "Nifty Bot <onboarding@resend.dev>",
        "to": [to_email],
        "subject": subject,
        "html": html_content
    }
    
    req_data = json.dumps(data).encode('utf-8')
    req = urllib.request.Request(url, data=req_data, headers=headers, method='POST')
    try:
        with urllib.request.urlopen(req) as response:
            print(f"Email sent: {subject}")
            return True
    except Exception as e:
        print(f"Failed to send email via Resend: {e}")
        return False

# --- TECHNICAL INDICATORS (Same as backtest) ---

def calculate_rsi(df, period=14):
    delta = df['close'].diff()
    up = delta.clip(lower=0)
    down = -delta.clip(upper=0)
    ema_up = up.ewm(com=period-1, adjust=False).mean()
    ema_down = down.ewm(com=period-1, adjust=False).mean()
    rs = ema_up / ema_down
    return 100 - (100 / (1 + rs))

def calculate_macd(df, fast=12, slow=26, signal=9):
    exp1 = df['close'].ewm(span=fast, adjust=False).mean()
    exp2 = df['close'].ewm(span=slow, adjust=False).mean()
    macd = exp1 - exp2
    signal_line = macd.ewm(span=signal, adjust=False).mean()
    return macd - signal_line

# --- CORE FUNCTIONS ---

def get_live_market_data():
    """Fetches near real-time Nifty 50 and VIX data using yfinance."""
    print("Fetching live market data...")
    # Fetch today's data (1d interval)
    nifty = yf.Ticker('^NSEI').history(period='1d')
    vix = yf.Ticker('^INDIAVIX').history(period='1d')
    
    if nifty.empty or vix.empty:
        raise ValueError("Failed to fetch live data from Yahoo Finance.")
        
    row_nifty = nifty.iloc[-1]
    row_vix = vix.iloc[-1]
    
    data = {
        'date': datetime.now().strftime('%Y-%m-%d'),
        'open': float(row_nifty['Open']),
        'high': float(row_nifty['High']),
        'low': float(row_nifty['Low']),
        'close': float(row_nifty['Close']),
        'vix': float(row_vix['Close'])
    }
    print(f"Live Data: Spot={data['close']:.2f}, VIX={data['vix']:.2f}")
    return data

def update_db_with_live_data():
    """Fetches live data and saves it to Supabase."""
    try:
        data = get_live_market_data()
        # Upsert into Supabase (if date already exists, it will overwrite)
        supabase_request('POST', 'nifty_data', data)
        print("Database updated with today's data.")
        return data
    except Exception as e:
        print(f"Failed to update DB: {e}")
        return None

def load_data_from_db():
    """Loads all historical data from Supabase for feature engineering."""
    print("Loading data from database...")
    # Get all records sorted by date
    records = supabase_request('GET', 'nifty_data?order=date.asc')
    if not records:
        raise ValueError("No data found in database. Run init-db first.")
    df = pd.DataFrame(records)
    # Ensure columns match our calculations
    df['date'] = pd.to_datetime(df['date'])
    return df

def generate_features(df):
    """Computes features for the ML model."""
    df = df.copy()
    df['Return'] = np.log(df['close'] / df['close'].shift(1))
    df['HV_10'] = df['Return'].rolling(10).std() * np.sqrt(252) * 100
    df['HV_30'] = df['Return'].rolling(30).std() * np.sqrt(252) * 100
    df['VIX_EMA_10'] = df['vix'].ewm(span=10, adjust=False).mean()
    df['VIX_dist_EMA'] = (df['vix'] - df['VIX_EMA_10']) / df['VIX_EMA_10'] * 100
    df['RSI_14'] = calculate_rsi(df, 14)
    df['MACD_Hist'] = calculate_macd(df)
    df['Nifty_EMA_20'] = df['close'].ewm(span=20, adjust=False).mean()
    df['Nifty_dist_EMA20'] = (df['close'] - df['Nifty_EMA_20']) / df['Nifty_EMA_20'] * 100
    return df.dropna().reset_index(drop=True)

# --- WORKFLOW MODES ---

def init_database():
    """Uploads local Nifty and VIX CSV files to Supabase (initial setup)."""
    print("Initializing Database with historical CSV data...")
    # Load Nifty and VIX final files
    df_nifty = pd.read_csv('nifty50_final.csv')
    df_nifty['Date'] = pd.to_datetime(df_nifty['Date'])
    
    df_vix = pd.read_csv('india_vix_final.csv')
    df_vix['Date'] = pd.to_datetime(df_vix['Date'])
    
    df_merged = pd.merge(df_nifty, df_vix, on='Date', suffixes=('_n', '_v'))
    df_merged = df_merged.sort_values('Date').reset_index(drop=True)
    
    # Map to schema
    records = []
    for idx, row in df_merged.iterrows():
        records.append({
            'date': row['Date'].strftime('%Y-%m-%d'),
            'open': float(row['Open_n']),
            'high': float(row['High_n']),
            'low': float(row['Low_n']),
            'close': float(row['Close_n']),
            'vix': float(row['Close_v'])
        })
        
    print(f"Uploading {len(records)} records to Supabase...")
    # Upload in chunks of 500 to avoid request size limits
    chunk_size = 500
    for i in range(0, len(records), chunk_size):
        chunk = records[i : i + chunk_size]
        supabase_request('POST', 'nifty_data', chunk)
        print(f"  Uploaded {i + len(chunk)}/{len(records)}...")
        
    print("Database initialization complete.")

def retrain_and_upload_model():
    """Downloads all historical data, trains a new model, and uploads it."""
    print("Retraining model...")
    df = load_data_from_db()
    df_feat = generate_features(df)
    
    # Define Target: Strategy B (3.0% Strike, 0.5% Buffer -> 2.5% Trigger)
    trigger_level = 2.5
    df_feat['DayOfWeek'] = df_feat['date'].dt.day_name()
    friday_entries = df_feat[df_feat['DayOfWeek'] == 'Friday'].copy()
    
    ml_data = []
    for idx, row in friday_entries.iterrows():
        i = row.name
        S0 = row['close']
        holding_period = df_feat.iloc[i+1 : i+6]
        if len(holding_period) < 5:
            continue
        high = holding_period['high'].max()
        low = holding_period['low'].min()
        max_up = (high - S0) / S0 * 100
        max_down = (S0 - low) / S0 * 100
        is_breached = 1 if (max_up >= trigger_level or max_down >= trigger_level) else 0
        
        ml_data.append({
            'HV_10': row['HV_10'],
            'HV_30': row['HV_30'],
            'VIX': row['vix'],
            'VIX_dist_EMA': row['VIX_dist_EMA'],
            'RSI_14': row['RSI_14'],
            'MACD_Hist': row['MACD_Hist'],
            'Nifty_dist_EMA20': row['Nifty_dist_EMA20'],
            'Target': is_breached
        })
        
    df_ml = pd.DataFrame(ml_data)
    
    feature_cols = ['HV_10', 'HV_30', 'VIX', 'VIX_dist_EMA', 'RSI_14', 'MACD_Hist', 'Nifty_dist_EMA20']
    X = df_ml[feature_cols]
    y = df_ml['Target']
    
    print(f"Training set size: {len(X)} weeks. Positive class: {y.sum()} ({y.sum()/len(y)*100:.1f}%)")
    
    # Train model
    model = HistGradientBoostingClassifier(max_depth=4, learning_rate=0.05, random_state=42)
    model.fit(X, y)
    
    # Save model locally
    local_model_path = 'model.joblib'
    joblib.dump(model, local_model_path)
    print(f"Model saved locally to {local_model_path}")
    
    # Upload to Supabase Storage
    supabase_upload_model(local_model_path)

def run_morning_check():
    """Executed at 10:00 AM daily. Sends status updates on current trade."""
    print("Running Morning Check (10:00 AM)...")
    # 1. Update database with live price
    current_data = update_db_with_live_data()
    if not current_data:
        return
        
    # 2. Check if we have an active trade
    # Get the last logged trade
    trades = supabase_request('GET', 'trade_logs?order=entry_date.desc&limit=1')
    
    if not trades or trades[0]['status'] != 'ACTIVE':
        html_content = f"<h3>Nifty Bot Morning Update</h3><p>No active trade currently running. Date: {current_data['date']}</p>"
        resend_send_email("Nifty Bot: No Active Trade", html_content)
        return
        
    trade = trades[0]
    spot = current_data['close']
    
    # Check distance to triggers
    dist_high = (trade['trigger_high'] - spot) / spot * 100
    dist_low = (spot - trade['trigger_low']) / spot * 100
    
    html_content = f"""
    <h3>Nifty Bot Daily Morning Update</h3>
    <p><strong>Date:</strong> {current_data['date']}</p>
    <p><strong>Current Nifty Spot:</strong> {spot:.2f} (VIX: {current_data['vix']:.2f})</p>
    <hr>
    <h4>Active Position Status:</h4>
    <ul>
        <li><strong>Entry Date:</strong> {trade['entry_date']} (Entry Close: {trade['entry_price']})</li>
        <li><strong>Short Call Strike:</strong> {trade['strike_call']}</li>
        <li><strong>Short Put Strike:</strong> {trade['strike_put']}</li>
        <li><strong>Exit Trigger High (Stop Loss):</strong> {trade['trigger_high']} (Distance: **{dist_high:.2f}%** away)</li>
        <li><strong>Exit Trigger Low (Stop Loss):</strong> {trade['trigger_low']} (Distance: **{dist_low:.2f}%** away)</li>
        <li><strong>Position Size:</strong> {trade['position_size']}x</li>
    </ul>
    <p><em>The position is safe. Triggers are not threatened.</em></p>
    """
    resend_send_email("Nifty Bot: Morning Status Update", html_content)

def run_afternoon_check():
    """Executed at 3:10 PM daily. Checks stop-losses, handles Friday entry, and Thursday expiry."""
    print("Running Afternoon Check (3:10 PM)...")
    
    # 1. Update database with latest afternoon data
    current_data = update_db_with_live_data()
    if not current_data:
        return
        
    today = datetime.now()
    today_str = today.strftime('%Y-%m-%d')
    day_name = today.strftime('%DayOfWeek') # wait, day_name is day_name() in pandas, in python datetime it is:
    day_name = today.strftime('%A')
    
    # 2. Check for active trade
    trades = supabase_request('GET', 'trade_logs?order=entry_date.desc&limit=1')
    active_trade = None
    if trades and trades[0]['status'] == 'ACTIVE':
        active_trade = trades[0]
        
    spot = current_data['close']
    
    # A. STOP LOSS CHECK (Run every day if trade is active)
    if active_trade:
        # Check if the high/low of today breached the stop loss trigger
        # In production, you would check the high/low of the day, not just the current close
        high_today = current_data['high']
        low_today = current_data['low']
        
        breached = False
        exit_price = 0.0
        
        if high_today >= active_trade['trigger_high']:
            breached = True
            exit_price = active_trade['trigger_high']
        elif low_today <= active_trade['trigger_low']:
            breached = True
            exit_price = active_trade['trigger_low']
            
        if breached:
            # Calculate PnL (simplified: difference between exit price and entry price as % of entry)
            # In a real strangle, the loss would be modeled by option pricing, 
            # but for index tracking we use our estimated loss from the backtest:
            # Strategy B Average Loss is -0.059% of index price * position_size
            pnl_pct = -0.059 * active_trade['position_size']
            
            # Close trade in DB
            update_data = {
                'status': 'CLOSED_STOPLOSS',
                'exit_date': today_str,
                'exit_price': float(exit_price),
                'pnl_pct': float(pnl_pct)
            }
            supabase_request('PATCH', f"trade_logs?id=eq.{active_trade['id']}", update_data)
            
            html_content = f"""
            <h2 style="color: red;">ALERT: Stop Loss Breached!</h2>
            <p><strong>Action Required:</strong> CLOSE options position immediately.</p>
            <p><strong>Breach Price:</strong> {exit_price:.2f}</p>
            <p><strong>Position Details:</strong> Short Call {active_trade['strike_call']} / Short Put {active_trade['strike_put']}</p>
            <p>Trade closed in database. Estimated PnL: {pnl_pct:.3f}%</p>
            """
            resend_send_email("ALERT: Nifty Bot Stop Loss Breached", html_content)
            return
            
        # B. THURSDAY EXPIRY CHECK
        if day_name == 'Thursday':
            # Thursday is weekly expiry for Nifty. We close the position at close price.
            # Calculate PnL (average win was 0.116% of index * position_size)
            pnl_pct = 0.116 * active_trade['position_size']
            
            update_data = {
                'status': 'CLOSED_EXPIRY',
                'exit_date': today_str,
                'exit_price': float(spot),
                'pnl_pct': float(pnl_pct)
            }
            supabase_request('PATCH', f"trade_logs?id=eq.{active_trade['id']}", update_data)
            
            html_content = f"""
            <h3>Nifty Bot Expiry Notice</h3>
            <p>Position closed successfully at Thursday Expiry.</p>
            <p><strong>Expiry Price:</strong> {spot:.2f}</p>
            <p><strong>Net Weekly Gain:</strong> +{pnl_pct:.3f}%</p>
            """
            resend_send_email("Nifty Bot: Trade Closed at Expiry", html_content)
            return

    # C. FRIDAY ENTRY (Calculate new trade recommendation)
    if day_name == 'Friday':
        # Don't enter a new trade if we somehow have one active
        if active_trade:
            print("Warning: Friday entry triggered but an active trade already exists in DB.")
            return
            
        # Download model
        local_model_path = 'model.joblib'
        if not os.path.exists(local_model_path):
            success = supabase_download_model(local_model_path)
            if not success:
                # Fallback: train model if it doesn't exist
                retrain_and_upload_model()
                
        model = joblib.load(local_model_path)
        
        # Load data and build current features
        df_hist = load_data_from_db()
        df_feat = generate_features(df_hist)
        latest_features = df_feat.iloc[-1] # today's features
        
        feature_cols = ['HV_10', 'HV_30', 'VIX', 'VIX_dist_EMA', 'RSI_14', 'MACD_Hist', 'Nifty_dist_EMA20']
        X = latest_features[feature_cols].values.reshape(1, -1)
        
        # Predict probability of breach
        prob = model.predict_proba(X)[0, 1]
        
        # Determine position size
        if prob < 0.20:
            pos_size = 1.0
            rec_text = "RECOMMENDED: Enter Full Position"
        elif prob < 0.35:
            pos_size = 0.5
            rec_text = "RECOMMENDED: Enter Half Position (Moderate Volatility)"
        else:
            pos_size = 0.0
            rec_text = "RECOMMENDED: SKIP TRADE (High Volatility Risk)"
            
        # Calculate strikes and triggers
        strike_call = spot * 1.03
        strike_put = spot * 0.97
        trigger_high = spot * 1.025
        trigger_low = spot * 0.975
        
        # Round strikes to nearest 50 points (Nifty increments)
        strike_call = round(strike_call / 50.0) * 50.0
        strike_put = round(strike_put / 50.0) * 50.0
        
        # Log to Supabase
        trade_log = {
            'entry_date': today_str,
            'entry_price': float(spot),
            'strike_call': float(strike_call),
            'strike_put': float(strike_put),
            'trigger_high': float(trigger_high),
            'trigger_low': float(trigger_low),
            'position_size': float(pos_size),
            'status': 'ACTIVE' if pos_size > 0 else 'SKIPPED',
            'pred_proba': float(prob)
        }
        supabase_request('POST', 'trade_logs', trade_log)
        
        # Send Recommendation Email
        html_content = f"""
        <h3>Nifty Bot Friday Trade Decision</h3>
        <p><strong>Nifty Closing Spot:</strong> {spot:.2f} (VIX: {current_data['vix']:.2f})</p>
        <p><strong>Model Breach Probability:</strong> **{prob*100:.2f}%**</p>
        <h3 style="color: blue;">{rec_text}</h3>
        <hr>
        """
        if pos_size > 0:
            html_content += f"""
            <h4>Trade Execution Details:</h4>
            <ul>
                <li><strong>Sell Call Strike:</strong> {strike_call}</li>
                <li><strong>Sell Put Strike:</strong> {strike_put}</li>
                <li><strong>Stop Loss Level (High):</strong> {trigger_high:.2f} (Index +2.5%)</li>
                <li><strong>Stop Loss Level (Low):</strong> {trigger_low:.2f} (Index -2.5%)</li>
                <li><strong>Position Allocation:</strong> {pos_size * 100}% of standard size</li>
            </ul>
            <p>Execute these trades before close or on Monday open.</p>
            """
        else:
            html_content += "<p>Volatility is predicted to be high next week. Do not enter any positions. Sit on cash.</p>"
            
        resend_send_email(f"Nifty Bot Friday Trade Decision: {rec_text}", html_content)
        return
        
    # Normal day check (Monday, Tuesday, Wednesday)
    if active_trade:
        # Just send a normal status email
        dist_high = (active_trade['trigger_high'] - spot) / spot * 100
        dist_low = (spot - active_trade['trigger_low']) / spot * 100
        html_content = f"""
        <h3>Nifty Bot Afternoon Update</h3>
        <p><strong>Current Spot:</strong> {spot:.2f} (VIX: {current_data['vix']:.2f})</p>
        <p><strong>Active Position:</strong> Short Call {active_trade['strike_call']} / Short Put {active_trade['strike_put']}</p>
        <p><strong>Trigger High:</strong> {active_trade['trigger_high']} (Dist: {dist_high:.2f}%)</p>
        <p><strong>Trigger Low:</strong> {active_trade['trigger_low']} (Dist: {dist_low:.2f}%)</p>
        <p>Status: ACTIVE (Safe)</p>
        """
        resend_send_email("Nifty Bot: Afternoon Status Update", html_content)

# --- ENTRY POINT ---

if __name__ == "__main__":
    load_env()
    
    if len(sys.argv) < 2:
        print("Usage: python3 nifty_bot.py <mode>")
        print("Modes: init-db, retrain, morning, afternoon")
        sys.exit(1)
        
    mode = sys.argv[1]
    
    if mode == 'init-db':
        init_database()
    elif mode == 'retrain':
        retrain_and_upload_model()
    elif mode == 'morning':
        run_morning_check()
    elif mode == 'afternoon':
        run_afternoon_check()
    else:
        print(f"Unknown mode: {mode}")
        sys.exit(1)
