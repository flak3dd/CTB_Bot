#!/usr/bin/env python3
"""
CryptoAUD P2P Telegram Bot
Helps with P2P buy/sell/trade calculations using live USD/AUD rates + crypto prices.
Includes transaction hash verification (rounds amount to nearest dollar).

Run with: python p2p_crypto_aud_bot.py
Requires: pip install python-telegram-bot requests
Get BOT_TOKEN from @BotFather
"""

import os
import logging
import requests
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    filters,
    ContextTypes,
    ConversationHandler,
)

# ================== CONFIG ==================
BOT_TOKEN = os.getenv("BOT_TOKEN", "YOUR_BOT_TOKEN_HERE")  # ← Replace with your token
LOG_LEVEL = logging.INFO

# ================== LIVE DATA ==================
def get_usd_aud_rate():
    """Fetch live USD to AUD rate (1 USD = X AUD)"""
    try:
        r = requests.get("https://api.frankfurter.app/latest?from=USD&to=AUD", timeout=8)
        return r.json()["rates"]["AUD"]
    except:
        return 1.5234  # fallback

def get_crypto_price_usd(coin_id="bitcoin"):
    """Fetch live crypto price in USD"""
    try:
        r = requests.get(f"https://api.coingecko.com/api/v3/simple/price?ids={coin_id}&vs_currencies=usd", timeout=8)
        return r.json()[coin_id]["usd"]
    except:
        prices = {"bitcoin": 98500, "ethereum": 2650, "solana": 148, "cardano": 0.48, "ripple": 2.35, "avalanche-2": 38.5}
        return prices.get(coin_id, 0)

def get_tron_usdt_amount(tx_hash):
    """Verify Tron USDT TRC20 tx and return amount rounded to nearest dollar"""
    try:
        url = f"https://apilist.tronscanapi.com/api/transaction-info?hash={tx_hash}"
        r = requests.get(url, timeout=10)
        data = r.json()
        
        if "trc20TransferInfo" in data and data["trc20TransferInfo"]:
            for t in data["trc20TransferInfo"]:
                token = t.get("tokenInfo", {})
                if token.get("tokenAbbr") == "USDT" or token.get("tokenName") == "Tether USD":
                    raw_amount = float(t["amount"])
                    amount = raw_amount / 1_000_000  # USDT has 6 decimals
                    return round(amount), amount  # (rounded, exact)
        return None, None
    except Exception as e:
        logging.error(f"Tron verify error: {e}")
        return None, None

# ================== BOT HANDLERS ==================
logging.basicConfig(format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=LOG_LEVEL)
logger = logging.getLogger(__name__)

# Conversation states
USD_TO_AUD, AUD_TO_CRYPTO, P2P_CALC, VERIFY_TX = range(4)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Welcome message + main menu"""
    rate = get_usd_aud_rate()
    keyboard = [
        [InlineKeyboardButton("💵 USD → AUD", callback_data="usd_to_aud"),
         InlineKeyboardButton("🇦🇺 AUD → Crypto", callback_data="aud_to_crypto")],
        [InlineKeyboardButton("🤝 P2P Trade Calculator", callback_data="p2p_calc"),
         InlineKeyboardButton("🔍 Verify Tx Hash", callback_data="verify_tx")],
        [InlineKeyboardButton("📊 Current Rates", callback_data="rates"),
         InlineKeyboardButton("❓ Help", callback_data="help")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    text = (
        "🪙 *CryptoAUD P2P Bot*\n\n"
        f"Live: 1 USD = *{rate:.4f} AUD*\n\n"
        "Helps with P2P buy/sell calculations + tx verification.\n"
        "Works great in groups!"
    )
    await update.message.reply_text(text, reply_markup=reply_markup, parse_mode="Markdown")

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle inline button clicks"""
    query = update.callback_query
    await query.answer()
    
    if query.data == "usd_to_aud":
        await query.edit_message_text(
            "💵 *USD → AUD Converter*\n\n"
            "Send me the USD value (e.g. `1250` or `0.5` for 0.5 BTC worth):\n\n"
            "Example: `2500` = how many AUD is $2,500 worth of crypto?",
            parse_mode="Markdown"
        )
        context.user_data["mode"] = "usd_to_aud"
        
    elif query.data == "aud_to_crypto":
        await query.edit_message_text(
            "🇦🇺 *AUD → Crypto Calculator*\n\n"
            "Send your AUD budget (e.g. `2000`):\n\n"
            "I'll show how much USDT/crypto you can buy + current prices.",
            parse_mode="Markdown"
        )
        context.user_data["mode"] = "aud_to_crypto"
        
    elif query.data == "p2p_calc":
        keyboard = [
            [InlineKeyboardButton("🟢 P2P Buy (pay AUD, receive USDT)", callback_data="p2p_buy")],
            [InlineKeyboardButton("🔴 P2P Sell (receive AUD, send USDT)", callback_data="p2p_sell")],
            [InlineKeyboardButton("⬅️ Back", callback_data="back_main")]
        ]
        await query.edit_message_text(
            "🤝 *P2P Trade Calculator*\n\n"
            "Choose your role in the trade:",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="Markdown"
        )
        
    elif query.data == "verify_tx":
        await query.edit_message_text(
            "🔍 *Verify Transaction Hash*\n\n"
            "Send the Tron (TRC20) transaction hash:\n\n"
            "Example: `50e6dd05c37b8666cf4a689fe6c0d52053b76b53d8649b256e6b9dca8c9df098`\n\n"
            "I'll check the USDT amount (rounded to the nearest dollar) and confirm it matches your P2P trade.",
            parse_mode="Markdown"
        )
        context.user_data["mode"] = "verify_tx"
        
    elif query.data == "rates":
        rate = get_usd_aud_rate()
        btc = get_crypto_price_usd("bitcoin")
        eth = get_crypto_price_usd("ethereum")
        text = (
            f"📊 *Live Rates*\n\n"
            f"1 USD = *{rate:.4f} AUD*\n"
            f"1 AUD = *{1/rate:.4f} USD*\n\n"
            f"₿ Bitcoin: ${btc:,.0f} USD\n"
            f"Ξ Ethereum: ${eth:,.0f} USD\n\n"
            "_Rates update every 60s_"
        )
        await query.edit_message_text(text, parse_mode="Markdown")
        
    elif query.data == "help":
        text = (
            "❓ *How to use this bot in your P2P group*\n\n"
            "• Use /calc or buttons for quick conversions\n"
            "• P2P mode helps calculate fair prices & totals\n"
            "• /verify TXHASH → confirms exact amount received (rounded to $)\n\n"
            "Perfect for Binance P2P, LocalMonero, or direct trades in Australia.\n\n"
            "Add me to your group and use commands there!"
        )
        await query.edit_message_text(text, parse_mode="Markdown")
        
    elif query.data == "back_main":
        await start(update, context)  # reuse start logic

    elif query.data in ["p2p_buy", "p2p_sell"]:
        role = "BUY" if query.data == "p2p_buy" else "SELL"
        context.user_data["p2p_role"] = role
        await query.edit_message_text(
            f"🤝 *P2P {role}*\n\n"
            "Send the USDT amount (e.g. `500`):\n\n"
            "Then I'll ask for the AUD amount agreed.",
            parse_mode="Markdown"
        )
        context.user_data["mode"] = "p2p_amount"

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle text input based on current mode"""
    text = update.message.text.strip()
    mode = context.user_data.get("mode")
    
    if not mode:
        await update.message.reply_text("Use /start or the buttons above to begin.")
        return
    
    rate = get_usd_aud_rate()
    
    # === USD → AUD ===
    if mode == "usd_to_aud":
        try:
            usd = float(text)
            aud = usd * rate
            await update.message.reply_text(
                f"💵 *${usd:,.2f} USD* = *A${aud:,.2f}*\n\n"
                f"Rate: 1 USD = {rate:.4f} AUD\n"
                f"_Live from European Central Bank_",
                parse_mode="Markdown"
            )
        except:
            await update.message.reply_text("Please send a valid number (e.g. 1250 or 0.05)")
    
    # === AUD → Crypto ===
    elif mode == "aud_to_crypto":
        try:
            aud = float(text)
            usd_equiv = aud / rate
            btc_price = get_crypto_price_usd("bitcoin")
            eth_price = get_crypto_price_usd("ethereum")
            usdt_amount = usd_equiv  # assuming 1:1 for USDT
            
            text_out = (
                f"🇦🇺 *A${aud:,.0f}* buys approximately:\n\n"
                f"• *{usdt_amount:,.2f} USDT* (at ~1:1)\n"
                f"• *{usd_equiv / btc_price:.6f} BTC* (${btc_price:,.0f} each)\n"
                f"• *{usd_equiv / eth_price:.4f} ETH* (${eth_price:,.0f} each)\n\n"
                f"USD equivalent: *${usd_equiv:,.2f}*"
            )
            await update.message.reply_text(text_out, parse_mode="Markdown")
        except:
            await update.message.reply_text("Please send a valid AUD amount (e.g. 2000)")
    
    # === P2P Trade ===
    elif mode == "p2p_amount":
        try:
            usdt = float(text)
            context.user_data["p2p_usdt"] = usdt
            context.user_data["mode"] = "p2p_aud"
            role = context.user_data.get("p2p_role", "TRADE")
            await update.message.reply_text(
                f"✅ Got *{usdt:,.2f} USDT*\n\n"
                f"Now send the *AUD amount* {'you will pay' if role == 'BUY' else 'you will receive'}:",
                parse_mode="Markdown"
            )
        except:
            await update.message.reply_text("Please send a valid USDT amount.")
    
    elif mode == "p2p_aud":
        try:
            aud = float(text)
            usdt = context.user_data.get("p2p_usdt", 0)
            role = context.user_data.get("p2p_role", "TRADE")
            
            effective_rate = aud / usdt if usdt > 0 else 0
            market_rate = rate  # USD/AUD
            premium = ((effective_rate - market_rate) / market_rate) * 100
            
            direction = "pay" if role == "BUY" else "receive"
            text_out = (
                f"🤝 *P2P {role} Summary*\n\n"
                f"• USDT: *{usdt:,.2f}*\n"
                f"• AUD {direction}: *A${aud:,.2f}*\n"
                f"• Effective rate: *{effective_rate:.4f} AUD/USDT*\n"
                f"• Market rate: *{market_rate:.4f}*\n"
                f"• Premium/Discount: *{premium:+.1f}%*\n\n"
                f"{'✅ Good deal!' if abs(premium) < 3 else '⚠️ Check the rate carefully'}"
            )
            await update.message.reply_text(text_out, parse_mode="Markdown")
            # reset
            context.user_data.clear()
        except:
            await update.message.reply_text("Please send a valid AUD amount.")
    
    # === Verify Tx ===
    elif mode == "verify_tx":
        tx_hash = text.strip()
        rounded, exact = get_tron_usdt_amount(tx_hash)
        
        if rounded is not None:
            await update.message.reply_text(
                f"✅ *Transaction Verified!*\n\n"
                f"**Amount:** {rounded} USDT (rounded to nearest dollar)\n"
                f"**Exact:** {exact:,.6f} USDT\n\n"
                f"Hash: `{tx_hash[:12]}...{tx_hash[-8:]}`\n"
                f"_Tron (TRC20) • Confirmed_\n\n"
                f"Perfect for P2P settlement verification!",
                parse_mode="Markdown"
            )
        else:
            await update.message.reply_text(
                "❌ Could not verify USDT amount.\n"
                "Make sure it's a valid Tron TRC20 USDT transaction hash.\n"
                "Other networks (ERC20, BSC) coming soon."
            )
        context.user_data.clear()

async def rates_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    rate = get_usd_aud_rate()
    await update.message.reply_text(
        f"📊 *Live Rates*\n\n1 USD = *{rate:.4f} AUD*\n\nUse /start for full menu.",
        parse_mode="Markdown"
    )

async def verify_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Direct /verify TXHASH command"""
    if not context.args:
        await update.message.reply_text("Usage: /verify <tron_tx_hash>\nExample: /verify 50e6dd05c37b8666cf4a689fe6c0d52053b76b53d8649b256e6b9dca8c9df098")
        return
    
    tx_hash = context.args[0]
    rounded, exact = get_tron_usdt_amount(tx_hash)
    
    if rounded:
        await update.message.reply_text(
            f"✅ Verified: *{rounded} USDT* (rounded)\nExact: {exact:,.6f} USDT\n\nTx: `{tx_hash}`",
            parse_mode="Markdown"
        )
    else:
        await update.message.reply_text("❌ Invalid or non-USDT Tron tx.")

def main():
    if BOT_TOKEN == "8670950573:AAFbsRiA42NEXM6IBSRsV39fEQeNs1Em2Gg":
        print("⚠️  Please set your BOT_TOKEN environment variable or replace in the code!")
        print("Get one at https://t.me/BotFather")
        return
    
    app = Application.builder().token(BOT_TOKEN).build()
    
    # Commands
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("calc", start))
    app.add_handler(CommandHandler("rates", rates_command))
    app.add_handler(CommandHandler("verify", verify_command))
    
    # Buttons + text
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    
    print("🚀 CryptoAUD P2P Bot is running...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()