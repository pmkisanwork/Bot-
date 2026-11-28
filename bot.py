import html
import io
import os
import re
import sqlite3
from pathlib import Path
from urllib.parse import quote

import qrcode
from telegram import InlineKeyboardButton as Btn, InlineKeyboardMarkup as Markup, Update
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

# Configure these in your hosting provider's Environment Variables.
BOT_TOKEN = os.environ["BOT_TOKEN"]
ADMIN_ID = int(os.environ["ADMIN_ID"])

UPI_ID = os.getenv("UPI_ID", "9876444780@ptyes")
PAYEE_NAME = os.getenv("PAYEE_NAME", "XICOR KEY SHOP")
DB_PATH = os.getenv("DB_PATH", "data/shop.db")

HTML = ParseMode.HTML
LINE = "━━━━━━━━━━━━━━━━"

# Prices are copied from the supplied bot.py. Confirm placeholder prices before launch.
RAGE_PRICES = {"day": 130, "week": 550, "month": 1000}
PRODUCTS = {
    "rage": {"name": "Rage", "icon": "🔥", "plans": RAGE_PRICES},
    "deadeye": {"name": "Dead Eye", "icon": "🎯", "plans": dict(RAGE_PRICES)},
    "winios": {"name": "Win iOS", "icon": "🪟", "plans": {"day": 120, "week": 450, "month": 900}},
    "kingios": {"name": "King iOS", "icon": "👑", "plans": {"day": 180, "week": 750, "month": 1900}},
    "kingmod": {"name": "King Mod", "icon": "⚡", "plans": dict(RAGE_PRICES)},
    "esign": {"name": "ESign Code", "icon": "🔏", "plans": {"code": 250}},
}
PLAN_LABEL = {"day": "1 Day", "week": "1 Week", "month": "1 Month", "code": "Code"}

# Ensure the database directory exists (use persistent storage on your host).
Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
db = sqlite3.connect(DB_PATH, check_same_thread=False)
db.execute(
    """CREATE TABLE IF NOT EXISTS orders(
        id INTEGER PRIMARY KEY,
        user_id INTEGER,
        username TEXT,
        product TEXT,
        plan TEXT,
        amount INTEGER,
        status TEXT DEFAULT 'pending',
        key TEXT
    )"""
)
db.commit()


def plan_text(product, plan):
    p = PRODUCTS[product]
    return f"{p['icon']} {p['name']} • {PLAN_LABEL[plan]}"


def make_qr(amount, order_id):
    uri = (
        f"upi://pay?pa={quote(UPI_ID)}&pn={quote(PAYEE_NAME)}&am={amount}"
        f"&cu=INR&tn={quote('Order ' + str(order_id))}"
    )
    buf = io.BytesIO()
    qrcode.make(uri).save(buf, format="PNG")
    buf.seek(0)
    return buf


def product_rows():
    rows, row = [], []
    for key, product in PRODUCTS.items():
        row.append(Btn(f"{product['icon']} {product['name']}", callback_data=f"p:{key}"))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    return rows


WELCOME = (
    f"✨ <b>𝗫𝗜𝗖𝗢𝗥 𝗞𝗘𝗬 𝗦𝗛𝗢𝗣</b> ✨\n{LINE}\n"
    "⚡ Instant approval • 🔒 Trusted • 💎 Premium keys\n"
    f"{LINE}\n🛒 <b>Select a product:</b>"
)


async def start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        WELCOME, parse_mode=HTML, reply_markup=Markup(product_rows())
    )


async def home(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await query.message.reply_text(
        WELCOME, parse_mode=HTML, reply_markup=Markup(product_rows())
    )


async def show_product(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    product_key = query.data.split(":")[1]
    product = PRODUCTS[product_key]
    rows = [
        [Btn(f"💎 {PLAN_LABEL[plan]} — ₹{price}", callback_data=f"b:{product_key}:{plan}")]
        for plan, price in product["plans"].items()
    ]
    rows.append([Btn("⬅️ Back", callback_data="home")])
    await query.message.reply_text(
        f"{product['icon']} <b>{product['name']}</b>\n{LINE}\n💳 <b>Choose your plan:</b>",
        parse_mode=HTML,
        reply_markup=Markup(rows),
    )


async def buy(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    _, product, plan = query.data.split(":")
    amount = PRODUCTS[product]["plans"][plan]
    user = query.from_user
    cursor = db.execute(
        "INSERT INTO orders(user_id, username, product, plan, amount) VALUES(?,?,?,?,?)",
        (user.id, user.username or user.first_name, product, plan, amount),
    )
    db.commit()
    order_id = cursor.lastrowid
    await query.message.reply_photo(
        make_qr(amount, order_id),
        caption=(
            f"🧾 <b>ORDER #{order_id}</b>\n{LINE}\n"
            f"📦 <b>Product:</b> {plan_text(product, plan)}\n"
            f"💰 <b>Amount:</b> ₹{amount}\n{LINE}\n"
            "📲 Scan the QR and pay the <b>exact amount</b>.\n"
            f"🏦 <b>UPI:</b> <code>{html.escape(UPI_ID)}</code>\n\n"
            "After paying, tap the button below and send your screenshot."
        ),
        parse_mode=HTML,
        reply_markup=Markup([[Btn("✅ I Have Paid", callback_data=f"paid:{order_id}")]]),
    )


async def paid(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    order_id = int(query.data.split(":")[1])
    row = db.execute(
        "SELECT user_id, status FROM orders WHERE id=?", (order_id,)
    ).fetchone()
    if not row or row[0] != query.from_user.id or row[1] != "pending":
        await query.message.reply_text("This order is not available for screenshot submission.")
        return
    ctx.user_data["await_ss"] = order_id
    await query.message.reply_text(
        f"📸 Send your payment screenshot for <b>Order #{order_id}</b>.",
        parse_mode=HTML,
    )


async def screenshot(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    order_id = ctx.user_data.get("await_ss")
    if not order_id:
        await update.message.reply_text("🛒 Please choose a product first. Send /start")
        return

    row = db.execute(
        "SELECT user_id, username, product, plan, amount, status FROM orders WHERE id=?",
        (order_id,),
    ).fetchone()
    if not row or row[0] != update.effective_user.id or row[5] != "pending":
        ctx.user_data.pop("await_ss", None)
        await update.message.reply_text("This order is no longer awaiting payment proof.")
        return

    ctx.user_data.pop("await_ss", None)
    user_id, username, product, plan, amount, _ = row
    safe_username = html.escape(username or "unknown")
    await ctx.bot.send_photo(
        ADMIN_ID,
        update.message.photo[-1].file_id,
        caption=(
            f"💳 <b>PAYMENT REQUEST</b>\n{LINE}\n"
            f"🧾 <b>Order:</b> #{order_id}\n"
            f"👤 <b>User:</b> @{safe_username} (<code>{user_id}</code>)\n"
            f"📦 <b>Product:</b> {plan_text(product, plan)}\n"
            f"💰 <b>Amount:</b> ₹{amount}"
        ),
        parse_mode=HTML,
        reply_markup=Markup(
            [[Btn("✅ Approve", callback_data=f"ok:{order_id}"),
              Btn("❌ Reject", callback_data=f"no:{order_id}")]]
        ),
    )
    await update.message.reply_text(
        "⏳ <b>Screenshot sent to admin.</b>\nYou will receive your key after approval.",
        parse_mode=HTML,
    )


async def decide(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query.from_user.id != ADMIN_ID:
        await query.answer("Admin only", show_alert=True)
        return

    action, order_id_text = query.data.split(":")
    order_id = int(order_id_text)
    row = db.execute(
        "SELECT user_id, product, plan, status FROM orders WHERE id=?", (order_id,)
    ).fetchone()
    if not row or row[3] != "pending":
        await query.answer("Already processed")
        return

    user_id, product, plan, _ = row
    base_caption = query.message.caption_html or ""

    if action == "no":
        db.execute("UPDATE orders SET status='rejected' WHERE id=?", (order_id,))
        db.commit()
        await query.answer("Rejected")
        await query.edit_message_caption(
            base_caption + "\n\n❌ <b>REJECTED</b>", parse_mode=HTML
        )
        await ctx.bot.send_message(
            user_id,
            f"❌ <b>Order #{order_id} was rejected.</b>\nPlease contact the shop admin.",
            parse_mode=HTML,
        )
        return

    db.execute("UPDATE orders SET status='awaiting_key' WHERE id=?", (order_id,))
    db.commit()
    await query.answer("Approved")
    await query.edit_message_caption(
        base_caption + "\n\n✅ <b>APPROVED</b> — send the key now",
        parse_mode=HTML,
    )
    await ctx.bot.send_message(
        user_id,
        f"✅ <b>Payment approved! (Order #{order_id})</b>\n🔑 Your key will be delivered shortly.",
        parse_mode=HTML,
    )
    await ctx.bot.send_message(
        ADMIN_ID,
        f"🔑 <b>Order #{order_id}</b> • {plan_text(product, plan)}\n{LINE}\n"
        "↩️ <b>Reply to this message</b> with the key.",
        parse_mode=HTML,
    )


async def receive_key(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID or not update.message.text:
        return

    order_id = None
    reply = update.message.reply_to_message
    if reply and reply.text:
        match = re.search(r"Order #(\d+)", reply.text)
        if match:
            order_id = int(match.group(1))

    if order_id is None:
        result = db.execute(
            "SELECT id FROM orders WHERE status='awaiting_key' ORDER BY id LIMIT 1"
        ).fetchone()
        if not result:
            return
        order_id = result[0]

    row = db.execute(
        "SELECT user_id, product, plan, status FROM orders WHERE id=?", (order_id,)
    ).fetchone()
    if not row or row[3] != "awaiting_key":
        await update.message.reply_text(f"⚠️ Order #{order_id} does not need a key.")
        return

    user_id, product, plan, _ = row
    key = update.message.text.strip()
    if not key:
        await update.message.reply_text("Please send a non-empty key.")
        return

    db.execute("UPDATE orders SET status='done', key=? WHERE id=?", (key, order_id))
    db.commit()
    await ctx.bot.send_message(
        user_id,
        f"🎉 <b>ORDER #{order_id} DELIVERED</b>\n{LINE}\n"
        f"📦 {plan_text(product, plan)}\n\n"
        f"🔑 <b>Your key:</b>\n<code>{html.escape(key)}</code>\n\n"
        "👆 Tap the key to copy.\n💎 Thank you for shopping with us!",
        parse_mode=HTML,
    )
    await update.message.reply_text(f"✅ Key delivered for Order #{order_id}.")


async def pending(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    rows = db.execute(
        "SELECT id, username, product, plan FROM orders WHERE status='awaiting_key'"
    ).fetchall()
    if not rows:
        await update.message.reply_text("✅ No orders waiting for a key.")
        return
    message = f"📋 <b>WAITING FOR KEY</b>\n{LINE}\n" + "\n".join(
        f"🧾 #{order_id} • @{html.escape(username or 'unknown')} • {plan_text(product, plan)}"
        for order_id, username, product, plan in rows
    )
    await update.message.reply_text(message, parse_mode=HTML)


def main():
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("pending", pending))
    app.add_handler(CallbackQueryHandler(home, pattern=r"^home$"))
    app.add_handler(CallbackQueryHandler(show_product, pattern=r"^p:"))
    app.add_handler(CallbackQueryHandler(buy, pattern=r"^b:"))
    app.add_handler(CallbackQueryHandler(paid, pattern=r"^paid:"))
    app.add_handler(CallbackQueryHandler(decide, pattern=r"^(ok|no):"))
    app.add_handler(MessageHandler(filters.PHOTO, screenshot))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, receive_key))
    app.run_polling()


if __name__ == "__main__":
    main()
