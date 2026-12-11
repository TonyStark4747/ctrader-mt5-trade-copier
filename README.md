# cTrader to MetaTrader 5 Trade Copier

A Python trade-copying experiment that monitors open positions from a cTrader FIX connection and mirrors entries and closures to a MetaTrader 5 account.

> **Important:** This software can place real financial orders. It is an engineering experiment, not financial advice or a trading strategy. Use a demo account, review every order path, and never run it unattended on a live account without thorough testing and independent risk controls.

## Features

- Connects to cTrader through a FIX client
- Connects to MetaTrader 5 through the Python integration
- Monitors cTrader positions in a polling loop
- Copies new buy and sell positions to MT5
- Converts cTrader position amounts into MT5 lot sizes
- Tracks source position IDs and destination MT5 tickets
- Closes the copied MT5 position when the source position closes
- Supports copying all symbols or filtering to one symbol
- Selects unavailable symbols in the MT5 Market Watch when possible
- Handles IOC and FOK filling-mode fallback
- Logs connection, order, close, and error events
- Supports graceful shutdown from the keyboard

## Architecture

```text
cTrader FIX account
        │
        ▼
  Position monitor
        │
        ├── New position ──► MT5 market order
        │
        └── Closed position ► MT5 close order
```

## Public-release requirements

The original working folder must not be uploaded as-is. Before publishing:

- Remove the raw `trade_copier_log.txt`.
- Remove every hard-coded broker password, account password, login, token, and connection secret.
- Rotate/revoke the credentials that were present in the original script.
- Remove account numbers, order tickets, position IDs, balances, leverage, prices, and execution history.
- Replace broker hosts and account identifiers with placeholders.
- Use environment variables or a local untracked `.env` file for secrets.
- Add `.env`, logs, exports, and runtime files to `.gitignore`.
- Keep the public repository limited to sanitized source, documentation, and demo configuration.

## Configuration pattern

Use environment variables instead of committing credentials:

```bash
export CTRADER_SERVER="demo.example.test"
export CTRADER_SENDER_COMP_ID="demo.sender"
export CTRADER_PASSWORD="replace-me-locally"
export MT5_LOGIN="00000000"
export MT5_PASSWORD="replace-me-locally"
export MT5_SERVER="DemoBroker-MT5"
```

The implementation should read these values at runtime and fail closed when required values are missing.

## Installation

Create a virtual environment and install the required Python packages:

```bash
python -m venv .venv
source .venv/bin/activate
pip install MetaTrader5 ejtraderCT
```

MetaTrader 5 must also be installed and available on the machine running the script. The cTrader FIX client must be configured for an authorized demo or production connection.

## Safe testing workflow

1. Use a demo cTrader account and a demo MT5 account.
2. Test with one symbol and the smallest supported volume.
3. Confirm symbol names and contract specifications match between brokers.
4. Open one source position and verify the destination order.
5. Close the source position and verify the destination close.
6. Test disconnects, rejected orders, duplicate events, and partial failures.
7. Add explicit limits for maximum volume, symbols, exposure, and daily loss before any live use.
8. Keep credentials outside Git and review logs before sharing them.

## Current behavior to review

- The copier sends market orders and may experience slippage.
- Source stop-loss and take-profit values are not currently copied.
- Volume conversion and broker contract sizes must be verified for every symbol.
- A network interruption can leave source and destination positions out of sync.
- The polling loop can observe duplicate or delayed events.
- There is no visible risk-management layer in the current script.
- Closing logic depends on the destination ticket still being available.

## Recommended improvements

- Load configuration from environment variables or a secrets manager.
- Add a dry-run mode that never calls `order_send`.
- Add maximum position size and total exposure limits.
- Add symbol mapping between cTrader and MT5 names.
- Copy and validate stop-loss and take-profit values.
- Persist source-to-destination mappings safely.
- Add idempotency and reconciliation after reconnects.
- Add structured logs with sensitive fields masked.
- Add alerting for rejected, partially completed, or mismatched orders.
- Require an explicit live-trading confirmation at startup.
- Add unit tests with mocked broker responses.

## Disclaimer

Trading leveraged instruments carries a high risk of loss. This project does not provide investment advice, guarantee execution quality, or guarantee profits. Use only with accounts and systems you are authorized to control.

## License

Add a license before publishing. Also confirm that the cTrader client library and any broker integration terms permit redistribution of the public source.
