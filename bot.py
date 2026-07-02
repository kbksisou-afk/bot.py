"""
Telegram Key Generator Bot
==========================
Token: 8597981636:AAFEujUUYtMmM6rAZjMRNhDcGgMaBTdIfqw
Owner ID: 7831995396
"""

import os
import sqlite3
import secrets
import string
import logging
import json
from datetime import datetime, timedelta
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    ConversationHandler,
    filters,
)

# ═══════════════════════════════════════════════════════════
# CONFIGURATION
# ═══════════════════════════════════════════════════════════
BOT_TOKEN = "8597981636:AAFEujUUYtMmM6rAZjMRNhDcGgMaBTdIfqw"
OWNER_ID = 7831995396
# ═══════════════════════════════════════════════════════════

# ─── States ───────────────────────────────────────────────
GEN_COUNT, GEN_TYPE, GEN_DURATION, GEN_CONFIRM = range(4)

# ─── Logging ───────────────────────────────────────────────
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# ─── Database ────────────────────────────────────────────
def init_db():
    conn = sqlite3.connect("keys.db")
    c = conn.cursor()
    
    c.execute("""
        CREATE TABLE IF NOT EXISTS keys (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            key_code TEXT UNIQUE,
            key_type TEXT,
            duration_days INTEGER,
            created_at TEXT,
            expires_at TEXT,
            is_used INTEGER DEFAULT 0,
            used_by INTEGER,
            used_by_name TEXT,
            used_at TEXT,
            status TEXT DEFAULT 'active',
            notes TEXT
        )
    """)
    
    c.execute("""
        CREATE TABLE IF NOT EXISTS verify_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            key_code TEXT,
            verified_by INTEGER,
            verified_by_name TEXT,
            result TEXT,
            details TEXT,
            verified_at TEXT
        )
    """)
    
    c.execute("""
        CREATE TABLE IF NOT EXISTS requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            username TEXT,
            token TEXT,
            status TEXT DEFAULT 'pending',
            created_at TEXT
        )
    """)
    
    conn.commit()
    conn.close()

def save_keys_batch(keys_data):
    conn = sqlite3.connect("keys.db")
    c = conn.cursor()
    c.executemany(
        """INSERT INTO keys (key_code, key_type, duration_days, created_at, expires_at, status, notes) 
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        keys_data
    )
    conn.commit()
    conn.close()

def get_key_info(key_code):
    conn = sqlite3.connect("keys.db")
    c = conn.cursor()
    c.execute(
        """SELECT key_code, key_type, duration_days, created_at, expires_at, 
                  is_used, used_by, used_by_name, used_at, status, notes 
           FROM keys WHERE key_code = ?""",
        (key_code,)
    )
    result = c.fetchone()
    conn.close()
    return result

def log_verification(key_code, user_id, user_name, result, details):
    conn = sqlite3.connect("keys.db")
    c = conn.cursor()
    c.execute(
        "INSERT INTO verify_log (key_code, verified_by, verified_by_name, result, details, verified_at) VALUES (?, ?, ?, ?, ?, ?)",
        (key_code, user_id, user_name, result, details, datetime.now().isoformat())
    )
    conn.commit()
    conn.close()

def get_stats():
    conn = sqlite3.connect("keys.db")
    c = conn.cursor()
    
    c.execute("SELECT COUNT(*) FROM keys WHERE status = 'active' AND is_used = 0")
    active = c.fetchone()[0]
    
    c.execute("SELECT COUNT(*) FROM keys WHERE is_used = 1")
    used = c.fetchone()[0]
    
    c.execute("SELECT COUNT(*) FROM keys WHERE key_type = 'LITE'")
    lite = c.fetchone()[0]
    
    c.execute("SELECT COUNT(*) FROM keys WHERE key_type = 'PRO'")
    pro = c.fetchone()[0]
    
    c.execute("SELECT COUNT(*) FROM keys")
    total = c.fetchone()[0]
    
    c.execute("SELECT COUNT(*) FROM keys WHERE status = 'expired'")
    expired = c.fetchone()[0]
    
    conn.close()
    return {
        "active": active, "used": used, "lite": lite, 
        "pro": pro, "total": total, "expired": expired
    }

def mark_expired_keys():
    conn = sqlite3.connect("keys.db")
    c = conn.cursor()
    now = datetime.now().isoformat()
    c.execute(
        "UPDATE keys SET status = 'expired' WHERE expires_at < ? AND status = 'active' AND is_used = 0",
        (now,)
    )
    conn.commit()
    conn.close()

# ─── Key Generator ─────────────────────────────────────────
def generate_key():
    chars = string.ascii_uppercase + string.digits
    safe_chars = "".join(c for c in chars if c not in "IO10")
    return "".join(secrets.choice(safe_chars) for _ in range(16))

# ─── Bot Handlers ──────────────────────────────────────────
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    
    if user.id == OWNER_ID:
        keyboard = [
            [InlineKeyboardButton("🔑 Generate Keys", callback_data="gen_keys")],
            [InlineKeyboardButton("🔍 Verify Key", callback_data="verify_key")],
            [InlineKeyboardButton("📊 Statistics", callback_data="stats")],
            [InlineKeyboardButton("📋 List Keys", callback_data="list_keys")],
            [InlineKeyboardButton("📜 Verify History", callback_data="verify_history")],
        ]
        await update.message.reply_text(
            f"👑 <b>Welcome, Owner!</b>\n\nChoose an option:",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML"
        )
    else:
        keyboard = [
            [InlineKeyboardButton("🔍 Verify My Key", callback_data="user_verify")],
        ]
        await update.message.reply_text(
            f"👋 Hello, {user.first_name}!\n\n"
            f"🔑 <b>Key Generator Bot</b>\n\n"
            f"📋 <b>How it works:</b>\n"
            f"1️⃣ Send your token\n"
            f"2️⃣ Owner reviews & approves\n"
            f"3️⃣ You receive a key\n\n"
            f"✉️ <b>Send your token now:</b>",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML"
        )

# ─── Generate Keys Flow ────────────────────────────────────
async def gen_keys_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    await query.edit_message_text(
        "🔑 <b>Generate Keys</b>\n\n"
        "Step 1/4: Enter number of keys (1-1000):",
        parse_mode="HTML"
    )
    return GEN_COUNT

async def gen_count(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        count = int(update.message.text.strip())
        if count < 1 or count > 1000:
            raise ValueError
    except ValueError:
        await update.message.reply_text("❌ Enter a number between 1 and 1000:")
        return GEN_COUNT
    
    context.user_data["gen_count"] = count
    
    keyboard = [
        [InlineKeyboardButton("⚡ LITE", callback_data="type_LITE")],
        [InlineKeyboardButton("🌟 PRO", callback_data="type_PRO")],
    ]
    
    await update.message.reply_text(
        f"✅ Count: <b>{count}</b>\n\nStep 2/4: Choose type:",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="HTML"
    )
    return GEN_TYPE

async def gen_type(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    key_type = query.data.split("_")[1]
    context.user_data["gen_type"] = key_type
    
    keyboard = [
        [InlineKeyboardButton("1 Day", callback_data="dur_1")],
        [InlineKeyboardButton("7 Days", callback_data="dur_7")],
        [InlineKeyboardButton("30 Days", callback_data="dur_30")],
    ]
    
    await query.edit_message_text(
        f"✅ Type: <b>{key_type}</b>\n\nStep 3/4: Choose duration:",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="HTML"
    )
    return GEN_DURATION

async def gen_duration(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    duration = int(query.data.split("_")[1])
    context.user_data["gen_duration"] = duration
    
    count = context.user_data["gen_count"]
    key_type = context.user_data["gen_type"]
    
    keyboard = [
        [
            InlineKeyboardButton("✅ Confirm & Generate", callback_data="confirm_gen"),
            InlineKeyboardButton("❌ Cancel", callback_data="cancel_gen"),
        ]
    ]
    
    await query.edit_message_text(
        f"📋 <b>Summary:</b>\n\n"
        f"🔢 Count: <code>{count}</code>\n"
        f"🏷️ Type: <code>{key_type}</code>\n"
        f"⏱️ Duration: <code>{duration} day(s)</code>\n\n"
        f"Confirm?",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="HTML"
    )
    return GEN_CONFIRM

async def gen_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    if query.data == "cancel_gen":
        await query.edit_message_text("❌ Cancelled.")
        context.user_data.clear()
        return ConversationHandler.END
    
    count = context.user_data["gen_count"]
    key_type = context.user_data["gen_type"]
    duration = context.user_data["gen_duration"]
    
    created_at = datetime.now()
    expires_at = created_at + timedelta(days=duration)
    
    keys_list = []
    db_data = []
    
    for i in range(count):
        key = generate_key()
        keys_list.append(key)
        db_data.append((
            key, key_type, duration,
            created_at.isoformat(), expires_at.isoformat(),
            "active", f"Batch: {count} keys"
        ))
    
    save_keys_batch(db_data)
    
    # Create TXT file
    file_content = f"""╔══════════════════════════════════════════════════════════════╗
║           KEY GENERATION REPORT - SECURE STORAGE             ║
╠══════════════════════════════════════════════════════════════╣
║ Generated:  {created_at.strftime('%Y-%m-%d %H:%M:%S')}
║ Type:       {key_type}
║ Duration:   {duration} day(s)
║ Expires:    {expires_at.strftime('%Y-%m-%d %H:%M:%S')}
║ Total:      {count} keys
║ Status:     ACTIVE
╠══════════════════════════════════════════════════════════════╣
║                         KEY LIST                             ║
╠══════════════════════════════════════════════════════════════╣
"""
    for i, key in enumerate(keys_list, 1):
        file_content += f"║ {i:04d}. {key}  [{key_type}]  [{duration}D]\n"
    
    file_content += "╚══════════════════════════════════════════════════════════════╝"
    
    timestamp = created_at.strftime('%Y%m%d_%H%M%S')
    txt_filename = f"KEYS_{key_type}_{duration}D_{timestamp}.txt"
    json_filename = f"KEYS_{key_type}_{duration}D_{timestamp}.json"
    
    txt_path = f"/mnt/agents/output/{txt_filename}"
    json_path = f"/mnt/agents/output/{json_filename}"
    
    with open(txt_path, "w", encoding="utf-8") as f:
        f.write(file_content)
    
    json_data = {
        "metadata": {
            "generated_at": created_at.isoformat(),
            "type": key_type,
            "duration_days": duration,
            "expires_at": expires_at.isoformat(),
            "total_keys": count,
            "status": "active"
        },
        "keys": [
            {
                "index": i+1,
                "key": k,
                "type": key_type,
                "duration": duration,
                "expires": expires_at.isoformat()
            }
            for i, k in enumerate(keys_list)
        ]
    }
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(json_data, f, indent=2)
    
    await query.edit_message_text(
        f"✅ <b>Keys Generated!</b>\n\n"
        f"🔢 Count: <code>{count}</code>\n"
        f"🏷️ Type: <code>{key_type}</code>\n"
        f"⏱️ Duration: <code>{duration}d</code>\n"
        f"📅 Expires: <code>{expires_at.strftime('%Y-%m-%d')}</code>\n\n"
        f"📁 Files sent below!",
        parse_mode="HTML"
    )
    
    with open(txt_path, "rb") as f:
        await context.bot.send_document(
            chat_id=OWNER_ID,
            document=f,
            caption=f"📄 TXT: {count} {key_type} keys ({duration} days)"
        )
    
    with open(json_path, "rb") as f:
        await context.bot.send_document(
            chat_id=OWNER_ID,
            document=f,
            caption=f"📊 JSON: {count} {key_type} keys ({duration} days)"
        )
    
    context.user_data.clear()
    return ConversationHandler.END

async def gen_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("❌ Cancelled.")
    context.user_data.clear()
    return ConversationHandler.END

# ─── Deep Verification ─────────────────────────────────────
async def verify_key_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    context.user_data["verify_mode"] = "owner" if update.effective_user.id == OWNER_ID else "user"
    
    await query.edit_message_text(
        "🔍 <b>Key Verification</b>\n\n"
        "Enter the 16-character key to verify:",
        parse_mode="HTML"
    )
    return "VERIFY_INPUT"

async def verify_key_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    key_code = update.message.text.strip().upper()
    user = update.effective_user
    
    if len(key_code) != 16 or not all(c in string.ascii_uppercase + string.digits for c in key_code):
        await update.message.reply_text(
            "❌ <b>Invalid Format!</b>\n\nKey must be exactly 16 characters (A-Z, 0-9).",
            parse_mode="HTML"
        )
        return ConversationHandler.END
    
    key_info = get_key_info(key_code)
    
    if not key_info:
        log_verification(key_code, user.id, user.first_name, "NOT_FOUND", "Key does not exist")
        await update.message.reply_text(
            "❌ <b>Key Not Found!</b>\n\nThis key does not exist in our system.",
            parse_mode="HTML"
        )
        return ConversationHandler.END
    
    (key_code, key_type, duration, created_at, expires_at,
     is_used, used_by, used_by_name, used_at, status, notes) = key_info
    
    now = datetime.now()
    expiry = datetime.fromisoformat(expires_at)
    
    if status == "expired" or now > expiry:
        result_status = "⛔ EXPIRED"
        result_color = "🔴"
        details = f"Expired on: {expires_at[:10]}"
        log_verification(key_code, user.id, user.first_name, "EXPIRED", details)
        
    elif is_used:
        result_status = "🔓 USED"
        result_color = "🟡"
        details = f"Used by: {used_by_name or 'Unknown'} (ID: {used_by})\nUsed at: {used_at[:19]}"
        log_verification(key_code, user.id, user.first_name, "USED", details)
        
    elif status == "active":
        result_status = "✅ ACTIVE"
        result_color = "🟢"
        days_left = (expiry - now).days
        hours_left = (expiry - now).seconds // 3600
        details = f"Days remaining: {days_left}d {hours_left}h"
        log_verification(key_code, user.id, user.first_name, "ACTIVE", details)
        
    else:
        result_status = "⚠️ UNKNOWN"
        result_color = "⚪"
        details = "Status unclear"
        log_verification(key_code, user.id, user.first_name, "UNKNOWN", details)
    
    report = f"""{result_color} <b>DEEP VERIFICATION REPORT</b> {result_color}

🔐 <b>Key:</b> <code>{key_code}</code>
🏷️ <b>Type:</b> {key_type}
📊 <b>Status:</b> {result_status}
⏱️ <b>Duration:</b> {duration} day(s)

📅 <b>Created:</b> {created_at[:19]}
📅 <b>Expires:</b> {expires_at[:19]}
{details}

📋 <b>Additional Info:</b>
• Used: {"Yes" if is_used else "No"}
• Notes: {notes or "None"}
"""
    
    if is_used:
        report += f"\n👤 <b>Used By:</b> {used_by_name or 'N/A'} (ID: {used_by})"
        report += f"\n🕐 <b>Used At:</b> {used_at[:19] if used_at else 'N/A'}"
    
    await update.message.reply_text(report, parse_mode="HTML")
    
    if user.id == OWNER_ID and status == "active" and not is_used:
        keyboard = [
            [InlineKeyboardButton("🚫 Revoke Key", callback_data=f"revoke_{key_code}")],
            [InlineKeyboardButton("🔙 Back", callback_data="back_main")],
        ]
        await update.message.reply_text(
            "👑 <b>Owner Actions:</b>",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML"
        )
    
    return ConversationHandler.END

async def verify_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("❌ Verification cancelled.")
    return ConversationHandler.END

# ─── Revoke Key ──────────────────────────────────────────
async def revoke_key(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    key_code = query.data.split("_")[1]
    
    conn = sqlite3.connect("keys.db")
    c = conn.cursor()
    c.execute("UPDATE keys SET status = 'revoked' WHERE key_code = ?", (key_code,))
    conn.commit()
    conn.close()
    
    await query.edit_message_text(
        f"🚫 <b>Key Revoked!</b>\n\n<code>{key_code}</code>\n\nThis key is now inactive.",
        parse_mode="HTML"
    )

# ─── Statistics ───────────────────────────────────────────
async def show_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    mark_expired_keys()
    stats = get_stats()
    
    keyboard = [[InlineKeyboardButton("🔙 Back", callback_data="back_main")]]
    
    await query.edit_message_text(
        f"📊 <b>Bot Statistics</b>\n\n"
        f"🔑 Total: <code>{stats['total']}</code>\n"
        f"✅ Active: <code>{stats['active']}</code>\n"
        f"🔓 Used: <code>{stats['used']}</code>\n"
        f"⛔ Expired: <code>{stats['expired']}</code>\n"
        f"───────────────\n"
        f"⚡ LITE: <code>{stats['lite']}</code>\n"
        f"🌟 PRO: <code>{stats['pro']}</code>",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="HTML"
    )

# ─── List Keys ───────────────────────────────────────────
async def list_keys(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    mark_expired_keys()
    
    conn = sqlite3.connect("keys.db")
    c = conn.cursor()
    c.execute(
        """SELECT key_code, key_type, duration_days, expires_at, is_used, status 
           FROM keys WHERE status = 'active' AND is_used = 0 ORDER BY created_at DESC LIMIT 30"""
    )
    keys = c.fetchall()
    conn.close()
    
    if not keys:
        text = "❌ No active keys."
    else:
        text = "📋 <b>Active Keys (Last 30):</b>\n\n"
        for key, ktype, dur, exp, used, status in keys:
            days_left = (datetime.fromisoformat(exp) - datetime.now()).days
            text += f"<code>{key}</code> | {ktype} | {dur}d | {days_left}d left\n"
    
    keyboard = [[InlineKeyboardButton("🔙 Back", callback_data="back_main")]]
    
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="HTML")

# ─── Verify History ─────────────────────────────────────
async def verify_history(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    conn = sqlite3.connect("keys.db")
    c = conn.cursor()
    c.execute(
        """SELECT key_code, verified_by_name, result, details, verified_at 
           FROM verify_log ORDER BY verified_at DESC LIMIT 20"""
    )
    logs = c.fetchall()
    conn.close()
    
    if not logs:
        text = "📜 No verification history."
    else:
        text = "📜 <b>Last 20 Verifications:</b>\n\n"
        for key, name, result, details, time in logs:
            emoji = "🟢" if result == "ACTIVE" else "🔴" if result == "EXPIRED" else "🟡" if result == "USED" else "⚪"
            text += f"{emoji} <code>{key[:8]}...</code> | {result} | {name}\n"
    
    keyboard = [[InlineKeyboardButton("🔙 Back", callback_data="back_main")]]
    
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="HTML")

# ─── Back to Main ────────────────────────────────────────
async def back_main(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    if update.effective_user.id == OWNER_ID:
        keyboard = [
            [InlineKeyboardButton("🔑 Generate Keys", callback_data="gen_keys")],
            [InlineKeyboardButton("🔍 Verify Key", callback_data="verify_key")],
            [InlineKeyboardButton("📊 Statistics", callback_data="stats")],
            [InlineKeyboardButton("📋 List Keys", callback_data="list_keys")],
            [InlineKeyboardButton("📜 Verify History", callback_data="verify_history")],
        ]
        text = "👑 <b>Welcome, Owner!</b>\n\nChoose an option:"
    else:
        keyboard = [[InlineKeyboardButton("🔍 Verify My Key", callback_data="user_verify")]]
        text = "👋 <b>Welcome!</b>\n\nSend your token or verify a key:"
    
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="HTML")

# ─── User Token Request ──────────────────────────────────
async def handle_token(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if user.id == OWNER_ID:
        return
    
    token = update.message.text.strip()
    
    conn = sqlite3.connect("keys.db")
    c = conn.cursor()
    c.execute(
        "INSERT INTO requests (user_id, username, token, created_at) VALUES (?, ?, ?, ?)",
        (user.id, user.username or "N/A", token, datetime.now().isoformat())
    )
    conn.commit()
    conn.close()
    
    keyboard = [
        [
            InlineKeyboardButton("✅ Approve", callback_data=f"req_approve|{user.id}|{user.first_name}"),
            InlineKeyboardButton("❌ Reject", callback_data=f"req_reject|{user.id}|{user.first_name}"),
        ]
    ]
    
    await context.bot.send_message(
        chat_id=OWNER_ID,
        text=(
            f"🔔 <b>New Request</b>\n\n"
            f"👤 {user.first_name} | <code>{user.id}</code>\n"
            f"📛 @{user.username or 'N/A'}\n"
            f"🔐 <code>{token}</code>"
        ),
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="HTML",
    )
    
    await update.message.reply_text("⏳ Request sent to owner...")

# ─── Approve/Reject ──────────────────────────────────────
async def handle_request(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    action, user_id, user_name = query.data.split("|")
    user_id = int(user_id)
    
    if action == "req_approve":
        conn = sqlite3.connect("keys.db")
        c = conn.cursor()
        c.execute(
            "SELECT key_code, key_type, duration_days, expires_at FROM keys WHERE is_used = 0 AND status = 'active' LIMIT 1"
        )
        result = c.fetchone()
        
        if not result:
            await query.edit_message_text(query.message.text + "\n\n❌ <b>No keys available!</b>", parse_mode="HTML")
            conn.close()
            return
        
        key, ktype, dur, exp = result
        c.execute(
            "UPDATE keys SET is_used = 1, used_by = ?, used_by_name = ?, used_at = ? WHERE key_code = ?",
            (user_id, user_name, datetime.now().isoformat(), key)
        )
        conn.commit()
        conn.close()
        
        await context.bot.send_message(
            chat_id=user_id,
            text=(
                f"🎉 <b>Approved!</b>\n\n"
                f"🔐 <code>{key}</code>\n"
                f"🏷️ {ktype} | {dur}d | Exp: {exp[:10]}"
            ),
            parse_mode="HTML",
        )
        
        await query.edit_message_text(
            query.message.text + f"\n\n✅ Sent: <code>{key}</code>",
            parse_mode="HTML"
        )
        
    elif action == "req_reject":
        await context.bot.send_message(
            chat_id=user_id,
            text="❌ <b>Rejected.</b>",
            parse_mode="HTML",
        )
        await query.edit_message_text(query.message.text + "\n\n❌ <b>REJECTED</b>", parse_mode="HTML")

# ─── Error Handler ───────────────────────────────────────
async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    logger.error(f"Error: {context.error}")

# ─── Main ────────────────────────────────────────────────
def main():
    init_db()
    
    application = Application.builder().token(BOT_TOKEN).build()
    
    gen_conv = ConversationHandler(
        entry_points=[CallbackQueryHandler(gen_keys_start, pattern="^gen_keys$")],
        states={
            GEN_COUNT: [MessageHandler(filters.TEXT & ~filters.COMMAND, gen_count)],
            GEN_TYPE: [CallbackQueryHandler(gen_type, pattern="^type_")],
            GEN_DURATION: [CallbackQueryHandler(gen_duration, pattern="^dur_")],
            GEN_CONFIRM: [CallbackQueryHandler(gen_confirm, pattern="^confirm_gen$|^cancel_gen$")],
        },
        fallbacks=[CommandHandler("cancel", gen_cancel)],
    )
    
    verify_conv = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(verify_key_start, pattern="^verify_key$"),
            CallbackQueryHandler(verify_key_start, pattern="^user_verify$"),
        ],
        states={
            "VERIFY_INPUT": [MessageHandler(filters.TEXT & ~filters.COMMAND, verify_key_input)],
        },
        fallbacks=[CommandHandler("cancel", verify_cancel)],
    )
    
    application.add_handler(CommandHandler("start", start))
    application.add_handler(gen_conv)
    application.add_handler(verify_conv)
    application.add_handler(CallbackQueryHandler(show_stats, pattern="^stats$"))
    application.add_handler(CallbackQueryHandler(list_keys, pattern="^list_keys$"))
    application.add_handler(CallbackQueryHandler(verify_history, pattern="^verify_history$"))
    application.add_handler(CallbackQueryHandler(revoke_key, pattern="^revoke_"))
    application.add_handler(CallbackQueryHandler(back_main, pattern="^back_main$"))
    application.add_handler(CallbackQueryHandler(handle_request, pattern="^req_"))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_token))
    
    application.add_error_handler(error_handler)
    
    logger.info("Bot started!")
    application.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
