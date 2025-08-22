from flask import Flask, request, render_template
import numpy as np
import pandas as pd
import yfinance as yf
from datetime import datetime, timedelta
import warnings
import os
import time

# Suppress warnings
warnings.filterwarnings('ignore')
pd.options.mode.chained_assignment = None

app = Flask(__name__)

# Function definitions (same as provided)
def above_15(data, ticker):
    """
    Check for a day with >15% return and return the index of that day.
    Returns None if no such day is found.
    """
    for i in range(1, len(data)):
        current_close = data['Close'].iloc[i].item()
        prev_close = data['Close'].iloc[i-1].item()
        # third_close = data['Close'].iloc[i-2].item()
        # forth_close = 
        if (current_close - prev_close) / prev_close * 100 > 10:
            return i
        # elif (current_close - third_close) / third_close * 100 > 15:
        #     return i
    return None

def calculate_ema(df, period):
    """
    Calculate Exponential Moving Average (EMA) for a given period.
    Returns None if insufficient data.
    """
    if len(df) < period:
        return None
    return df['Close'].ewm(span=period, adjust=False).mean()

def is_consolidating(data, surge_index, consolidation_days=8, consolidation_range=0.1):
    """
    Check if the stock is consolidating after the surge.
    Consolidation: Price stays within ±5% of the high for at least consolidation_days.
    """
    if surge_index is None or surge_index + consolidation_days >= len(data):
        return False
    surge_high = data['Close'].iloc[surge_index].item()
    upper_bound = surge_high * (1 + consolidation_range)
    lower_bound = surge_high * (1 - consolidation_range)
    for i in range(surge_index + 1, surge_index + consolidation_days + 1):
        if i >= len(data):
            return False
        current_price = data['Close'].iloc[i].item()
        if current_price > upper_bound or current_price < lower_bound:
            return False
    return True

def volume_contraction(data, surge_index, consolidation_days=8, threshold=0.05):
    """
    Check for volume contraction during the consolidation period.
    Returns True if the average volume during consolidation is less than
    threshold * surge day volume or if volumes are decreasing.
    """
    if surge_index is None or surge_index + consolidation_days >= len(data):
        return False
    surge_volume = data['Volume'].iloc[surge_index].item()
    consolidation_volumes = data['Volume'].iloc[surge_index + 1: surge_index + consolidation_days + 1].values
    if len(consolidation_volumes) < consolidation_days:
        return False
    avg_consolidation_volume = np.mean(consolidation_volumes)
    if avg_consolidation_volume < surge_volume * threshold:
        return True
    decreasing_volumes = all(consolidation_volumes[i] >= consolidation_volumes[i+1]
                           for i in range(len(consolidation_volumes)-1))
    return decreasing_volumes

def is_positive_close(data):
    """
    Check if the stock's last closing price is positive compared to the previous day's close.
    """
    if len(data) < 2:
        return False
    last_close = data['Close'].iloc[-1].item()
    prev_close = data['Close'].iloc[-2].item()
    return last_close > prev_close

@app.route('/', methods=['GET', 'POST'])
def index():
    results = []
    error = None
    if request.method == 'POST':
        # Check if file and lookback days are provided
        if 'file' not in request.files or 'lookback_days' not in request.form:
            error = "Please upload a CSV file and specify lookback days."
        else:
            file = request.files['file']
            lookback_days = request.form['lookback_days']
            
            # Validate inputs
            if file.filename == '':
                error = "No file selected."
            elif not file.filename.endswith('.csv'):
                error = "Please upload a CSV file."
            else:
                try:
                    lookback_days = int(lookback_days)
                    if lookback_days <= 0:
                        error = "Lookback days must be a positive integer."
                    else:
                        # Read CSV file
                        symbol_name_csv = pd.read_csv(file)
                        if 'Symbol' not in symbol_name_csv.columns:
                            error = "CSV file must contain a 'Symbol' column."
                        else:
                            nse_stock = [symbol + '.NS' for symbol in symbol_name_csv['Symbol']]
                            # nse_stock = ['VSSL.NS']
                            end_date = datetime.today()
                            # end_date = datetime.today() - timedelta(days=1)
                            start_date = end_date - timedelta(days=lookback_days)
                            date_in_web = datetime.today().date()
                            # date_in_web = (datetime.today() - timedelta(days=1)).date()

                            for ticker in nse_stock:
                                try:
                                    data = yf.download(ticker, start=start_date, end=end_date, interval="1d", progress=False)
                                    if data.empty:
                                        continue

                                    surge_index = above_15(data, ticker)
                                    if surge_index is None:
                                        continue

                                    ema_20 = calculate_ema(data, 20)
                                    if ema_20 is None:
                                        continue

                                    data['EMA_20'] = ema_20
                                    current_price = data['Close'].iloc[-1].item()
                                    ema_value = data['EMA_20'].iloc[-1].item()
                                    above_ema_20 = current_price > ema_value

                                    consolidating = is_consolidating(data, surge_index, consolidation_days=8, consolidation_range=0.1)
                                    vol_contracting = volume_contraction(data, surge_index, consolidation_days=8, threshold=0.5)
                                    positive_close = is_positive_close(data)

                                    s_name = ticker.split('.')[0]

                                    if above_ema_20 and consolidating and vol_contracting and positive_close:
                                        # results.append(ticker)
                                        results.append({
                                        'ticker': s_name,
                                        'current_price': round(current_price, 2),
                                        'ema': round(ema_value, 2),
                                        'date': date_in_web
                                    })
                                    time.sleep(0.1)
                                except Exception as e:
                                    print(f"Error processing {ticker}: {e}")
                                    continue
                            
                except ValueError:
                    error = "Lookback days must be a valid integer."
                except Exception as e:
                    error = f"Error reading CSV file: {e}"

    return render_template('index.html', results=results, error=error)

if __name__ == '__main__':
    port = int(os.environ.get("PORT", 5000))  # Render gives you a dynamic port
    app.run(host="0.0.0.0", port=port, debug=False)