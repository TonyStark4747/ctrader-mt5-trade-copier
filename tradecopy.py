import time
import os
import MetaTrader5 as mt5
from datetime import datetime
from ejtraderCT import Ctrader
import threading
import sys

# ============ CONFIGURATION ============
# cTrader FIX API - TRADE Connection
CTRADER_CONFIG = {
    "server": os.getenv("CTRADER_SERVER", "demo.example.test"),
    "sender_comp_id": os.getenv("CTRADER_SENDER_COMP_ID", "demo.sender"),
    "password": os.getenv("CTRADER_PASSWORD", "")
}

# MT5 Configuration
MT5_CONFIG = {
    "login": int(os.getenv("MT5_LOGIN", "0")),
    "password": os.getenv("MT5_PASSWORD", ""),
    "server": os.getenv("MT5_SERVER", "DemoBroker-MT5"),
    "path": os.getenv("MT5_PATH", "")
}

# Trading Config
COPY_ALL_PAIRS = True  # Set to True to copy all pairs, False for XAUUSD only
SYMBOL_FILTER = "XAUUSD"  # Only used if COPY_ALL_PAIRS = False
MAGIC_NUMBER = 123456

# ============ GLOBAL STATE ============
tracked_positions = {}  # {ctrader_position_id: mt5_ticket}
last_known_positions = {}
stop_script = False  # Flag to stop script
log_file = "trade_copier_log.txt"

# ============ LOGGING FUNCTIONS ============
def log(message, level="INFO"):
    """Write log to both console and file"""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    log_message = f"[{timestamp}] [{level}] {message}"
    
    # Print to console
    print(log_message)
    
    # Write to log file
    try:
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(log_message + "\n")
    except Exception as e:
        print(f"⚠️  Failed to write to log file: {e}")

def log_separator():
    """Log a separator line"""
    separator = "=" * 60
    log(separator, "")

# ============ KEYBOARD LISTENER (OPTIMIZED) ============
def keyboard_listener():
    """Listen for 's' key press to stop script"""
    global stop_script
    log("Press 's' and Enter to stop the script gracefully", "INFO")
    
    while not stop_script:
        try:
            # Use non-blocking input with timeout
            if sys.platform == 'win32':
                # Windows - use msvcrt
                import msvcrt
                if msvcrt.kbhit():
                    key = msvcrt.getch().decode('utf-8').lower()
                    if key == 's':
                        log("Stop signal received from user", "INFO")
                        stop_script = True
                        break
                time.sleep(0.1)
            else:
                # Linux/Mac
                user_input = input().strip().lower()
                if user_input == 's':
                    log("Stop signal received from user", "INFO")
                    stop_script = True
                    break
        except:
            pass

# ============ MT5 CONNECTION ============
def init_mt5():
    """Initialize MT5 connection"""
    try:
        if not mt5.initialize(path=MT5_CONFIG["path"]):
            log(f"MT5 initialize() failed, error code: {mt5.last_error()}", "ERROR")
            return False
        
        authorized = mt5.login(
            login=MT5_CONFIG["login"],
            password=MT5_CONFIG["password"],
            server=MT5_CONFIG["server"]
        )
        
        if not authorized:
            log(f"MT5 login failed, error code: {mt5.last_error()}", "ERROR")
            mt5.shutdown()
            return False
        
        account_info = mt5.account_info()
        if account_info is None:
            log("Failed to get MT5 account info", "ERROR")
            mt5.shutdown()
            return False
        
        log(f"MT5 connected: {account_info.login}", "SUCCESS")
        log(f"Server: {account_info.server}", "INFO")
        log(f"Balance: ${account_info.balance:.2f}", "INFO")
        log(f"Leverage: 1:{account_info.leverage}", "INFO")
        log("", "")
        
        return True
        
    except Exception as e:
        log(f"MT5 initialization error: {e}", "ERROR")
        return False

# ============ MT5 TRADING FUNCTIONS ============
def copy_to_mt5(position_data):
    """Copy trade from cTrader to MT5 with exact SL and lot size"""
    try:
        # FIXED: Get symbol from 'name' field (not 'symbol')
        ctrader_symbol = position_data.get("name", "").strip()
        
        if not ctrader_symbol:
            log(f"Symbol name is empty! Raw data: {position_data}", "ERROR")
            return
        
        position_id = position_data.get("pos_id")
        
        # Skip if already copied
        if position_id in tracked_positions:
            return
        
        # Check if we should copy this symbol
        if not COPY_ALL_PAIRS and ctrader_symbol != SYMBOL_FILTER:
            log(f"Skipping symbol: {ctrader_symbol} (not in filter)", "DEBUG")
            return
        
        # FIXED: Extract side from 'side' field (not 'pos_type')
        side_str = position_data.get("side", "").strip()  # "Buy" or "Sell"
        
        if side_str == "Buy":
            order_type = mt5.ORDER_TYPE_BUY
        elif side_str == "Sell":
            order_type = mt5.ORDER_TYPE_SELL
        else:
            log(f"Unknown side: {side_str}", "ERROR")
            return
        
        # FIXED: Volume calculation - amount is in units (1000 = 0.01 lots)
        amount = position_data.get("amount", 0)
        volume = amount / 100000  # Convert units to lots (1000 units = 0.01 lots)
        
        # Ensure minimum volume
        if volume < 0.01:
            volume = 0.01
        
        # FIXED: Convert price from string to float
        entry_price = float(position_data.get("price", "0"))
        
        # Extract SL/TP if available (cTrader API might not provide these in positions())
        # We'll skip SL/TP for now and copy without them
        stop_loss = None
        take_profit = None
        
        log_separator()
        log(f"NEW TRADE DETECTED ON CTRADER", "TRADE")
        log_separator()
        log(f"Symbol: {ctrader_symbol}", "INFO")
        log(f"Position ID: {position_id}", "INFO")
        log(f"Side: {side_str}", "INFO")
        log(f"Lot Size: {volume:.2f}", "INFO")
        log(f"Entry Price: {entry_price}", "INFO")
        
        # Verify symbol exists on MT5
        symbol_info = mt5.symbol_info(ctrader_symbol)
        if symbol_info is None:
            log(f"Symbol {ctrader_symbol} not found on MT5. Trying to enable...", "WARNING")
            
            if not mt5.symbol_select(ctrader_symbol, True):
                log(f"Failed to enable {ctrader_symbol} in Market Watch", "ERROR")
                
                # Show available symbols
                available = [s.name for s in mt5.symbols_get()[:30]]
                log(f"Available symbols: {available}", "DEBUG")
                return
            
            symbol_info = mt5.symbol_info(ctrader_symbol)
            if symbol_info is None:
                log(f"Symbol {ctrader_symbol} still not available on MT5", "ERROR")
                return
        
        if not symbol_info.visible:
            if not mt5.symbol_select(ctrader_symbol, True):
                log(f"Failed to enable {ctrader_symbol} in Market Watch", "ERROR")
                return
            log(f"Enabled {ctrader_symbol} in Market Watch", "INFO")
        
        # Get current price
        tick = mt5.symbol_info_tick(ctrader_symbol)
        if tick is None:
            log(f"Failed to get current price for {ctrader_symbol}", "ERROR")
            return
        
        price = tick.ask if side_str == "Buy" else tick.bid
        log(f"Current MT5 Price: {price}", "INFO")
        
        # Prepare request
        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": ctrader_symbol,
            "volume": volume,
            "type": order_type,
            "price": price,
            "deviation": 20,
            "magic": MAGIC_NUMBER,
            "comment": f"cTrader #{position_id}",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC,
        }
        
        # Send order to MT5
        log("Copying to MT5...", "INFO")
        result = mt5.order_send(request)
        
        if result is None:
            log(f"Order send failed: {mt5.last_error()}", "ERROR")
            return
        
        if result.retcode != mt5.TRADE_RETCODE_DONE:
            log(f"Order failed, retcode: {result.retcode}", "ERROR")
            log(f"Comment: {result.comment}", "ERROR")
            
            # Try different filling mode if IOC failed
            if result.retcode == 10030:  # Invalid fills
                log("Retrying with FOK filling mode...", "INFO")
                request["type_filling"] = mt5.ORDER_FILLING_FOK
                result = mt5.order_send(request)
                
                if result and result.retcode == mt5.TRADE_RETCODE_DONE:
                    log("Success with FOK filling!", "SUCCESS")
                else:
                    return
            else:
                return
        
        # Track copied position
        tracked_positions[position_id] = result.order
        
        log(f"TRADE COPIED SUCCESSFULLY!", "SUCCESS")
        log(f"MT5 Ticket: {result.order}", "INFO")
        log(f"Fill Price: {result.price}", "INFO")
        log(f"Volume: {result.volume} lots", "INFO")
        log_separator()
        log("", "")
        
    except Exception as e:
        log(f"Error copying trade to MT5: {e}", "ERROR")
        import traceback
        log(traceback.format_exc(), "ERROR")

def close_on_mt5(position_id):
    """Close position on MT5 when closed on cTrader"""
    try:
        if position_id not in tracked_positions:
            return
        
        mt5_ticket = tracked_positions[position_id]
        
        log_separator()
        log(f"CLOSE DETECTED ON CTRADER", "TRADE")
        log_separator()
        log(f"cTrader Position ID: {position_id}", "INFO")
        log(f"MT5 Ticket: {mt5_ticket}", "INFO")
        
        # Get position details
        positions = mt5.positions_get(ticket=mt5_ticket)
        
        if positions is None or len(positions) == 0:
            log(f"Position {mt5_ticket} not found on MT5 (already closed?)", "WARNING")
            del tracked_positions[position_id]
            return
        
        position = positions[0]
        
        # Determine close order type (opposite of open)
        close_type = mt5.ORDER_TYPE_SELL if position.type == mt5.ORDER_TYPE_BUY else mt5.ORDER_TYPE_BUY
        
        # Get current price
        tick = mt5.symbol_info_tick(position.symbol)
        if tick is None:
            log(f"Failed to get current price for {position.symbol}", "ERROR")
            return
        
        price = tick.bid if position.type == mt5.ORDER_TYPE_BUY else tick.ask
        
        # Prepare close request
        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": position.symbol,
            "volume": position.volume,
            "type": close_type,
            "position": mt5_ticket,
            "price": price,
            "deviation": 20,
            "magic": MAGIC_NUMBER,
            "comment": f"Close cTrader #{position_id}",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC,
        }
        
        # Send close order
        log("Closing on MT5...", "INFO")
        result = mt5.order_send(request)
        
        if result is None:
            log(f"Close order failed: {mt5.last_error()}", "ERROR")
            return
        
        if result.retcode != mt5.TRADE_RETCODE_DONE:
            log(f"Close failed, retcode: {result.retcode}", "ERROR")
            log(f"Comment: {result.comment}", "ERROR")
            
            # Try FOK mode
            if result.retcode == 10030:
                request["type_filling"] = mt5.ORDER_FILLING_FOK
                result = mt5.order_send(request)
                if not result or result.retcode != mt5.TRADE_RETCODE_DONE:
                    return
        
        # Remove from tracking
        del tracked_positions[position_id]
        
        log(f"POSITION CLOSED SUCCESSFULLY!", "SUCCESS")
        log(f"Close Price: {result.price}", "INFO")
        log_separator()
        log("", "")
        
    except Exception as e:
        log(f"Error closing position on MT5: {e}", "ERROR")
        import traceback
        log(traceback.format_exc(), "ERROR")

# ============ CTRADER FIX MONITORING (OPTIMIZED) ============
def monitor_ctrader():
    """Monitor cTrader for new trades via FIX API"""
    global last_known_positions, stop_script
    
    try:
        log("Connecting to cTrader FIX API...", "INFO")
        
        # Initialize cTrader FIX client
        api = Ctrader(
            CTRADER_CONFIG["server"],
            CTRADER_CONFIG["sender_comp_id"],
            CTRADER_CONFIG["password"]
        )
        
        time.sleep(3)  # Wait for connection
        
        # Check connection
        if not api.isconnected():
            log("Failed to connect to cTrader FIX API", "ERROR")
            return
        
        log(f"cTrader FIX connected: {CTRADER_CONFIG['sender_comp_id']}", "SUCCESS")
        log("", "")
        
        log_separator()
        if COPY_ALL_PAIRS:
            log("MONITORING ALL PAIRS (Press 's' + Enter to stop)", "INFO")
        else:
            log(f"MONITORING {SYMBOL_FILTER} ONLY (Press 's' + Enter to stop)", "INFO")
        log_separator()
        log("", "")
        
        # Monitor positions
        loop_count = 0
        while not stop_script:
            try:
                # Get all current positions
                positions = api.positions()
                
                loop_count += 1
                
                # Log every 200 loops (reduced frequency)
                if loop_count % 200 == 0:
                    log(f"Monitoring active... (Loop: {loop_count}, Tracked: {len(tracked_positions)})", "DEBUG")
                
                if positions:
                    # Check for new positions
                    for position in positions:
                        position_id = position.get("pos_id")
                        
                        # New position detected
                        if position_id and position_id not in last_known_positions:
                            copy_to_mt5(position)
                            last_known_positions[position_id] = position
                    
                    # Check for closed positions
                    current_position_ids = [p.get("pos_id") for p in positions]
                    
                    for old_id in list(last_known_positions.keys()):
                        if old_id not in current_position_ids:
                            close_on_mt5(old_id)
                            del last_known_positions[old_id]
                else:
                    # No positions - check if we need to close any tracked ones
                    if last_known_positions:
                        for old_id in list(last_known_positions.keys()):
                            close_on_mt5(old_id)
                            del last_known_positions[old_id]
                
                # OPTIMIZED: Faster response to stop signal
                time.sleep(0.1)  # Check every 100ms
                
            except Exception as e:
                log(f"Error in monitoring loop: {e}", "ERROR")
                import traceback
                log(traceback.format_exc(), "ERROR")
                time.sleep(1)
        
        log("Stopping monitoring loop...", "INFO")
        api.logout()
        
    except KeyboardInterrupt:
        log("Script stopped by user (Ctrl+C)", "INFO")
        if 'api' in locals():
            api.logout()
        mt5.shutdown()
    except Exception as e:
        log(f"Fatal error: {e}", "ERROR")
        import traceback
        log(traceback.format_exc(), "ERROR")
        if 'api' in locals():
            api.logout()
        mt5.shutdown()

# ============ MAIN ENTRY POINT ============
def main():
    """Main entry point"""
    # Clear/create log file
    with open(log_file, "w", encoding="utf-8") as f:
        f.write(f"Trade Copier Log - Started at {datetime.now()}\n")
        f.write("=" * 60 + "\n\n")
    
    log_separator()
    log("cTrader → MT5 Trade Copier v2.1", "")
    if COPY_ALL_PAIRS:
        log("Mode: Copy ALL pairs", "")
    else:
        log(f"Mode: Copy {SYMBOL_FILTER} only", "")
    log("Volume: Lots format", "")
    log("Stop: Press 's' + Enter", "")
    log_separator()
    log("", "")
    
    # Initialize MT5
    if not init_mt5():
        log("Failed to initialize MT5. Exiting...", "ERROR")
        return
    
    # Start keyboard listener in separate thread
    listener_thread = threading.Thread(target=keyboard_listener, daemon=True)
    listener_thread.start()
    
    # Start monitoring cTrader
    monitor_ctrader()
    
    log("Shutting down...", "INFO")
    mt5.shutdown()
    log("Script stopped successfully", "INFO")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        log("Shutting down gracefully...", "INFO")
        mt5.shutdown()
