import logging
import sqlite3
from datetime import datetime, timedelta
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ApplicationBuilder, ContextTypes, CommandHandler, MessageHandler, CallbackQueryHandler, filters

# ================= CẤU HÌNH (BẠN SỬA Ở ĐÂY) =================
BOT_TOKEN = "8344403257:AAF0F3V3A29RLr6T1Rd9ZHdtTzby0IO67fM"
ADMIN_ID = 123456789  # Lấy ID của bạn từ @userinfobot
DB_NAME = "bot_data.db" # Tên file dữ liệu (Tự tạo)

# ================= KHỞI TẠO DATABASE (SQLITE) =================
def init_db():
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    
    # Bảng Người dùng (Lưu trạng thái: VIP, BANNED, NORMAL, PENDING)
    c.execute('''CREATE TABLE IF NOT EXISTS users 
                 (user_id INTEGER PRIMARY KEY, name TEXT, status TEXT)''')
    
    # Bảng Key (Lưu key và thời hạn)
    c.execute('''CREATE TABLE IF NOT EXISTS licenses 
                 (key_text TEXT PRIMARY KEY, status INTEGER DEFAULT 0, 
                  user_id INTEGER, activated_at TEXT, duration INTEGER DEFAULT 24)''')
    
    # Đảm bảo Admin luôn là VIP
    try:
        c.execute("INSERT INTO users (user_id, name, status) VALUES (?, 'Admin', 'VIP')", (ADMIN_ID,))
    except: pass
    
    conn.commit()
    conn.close()

# ================= CÁC HÀM HỖ TRỢ LOGIC =================
def get_user_status(user_id):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT status FROM users WHERE user_id = ?", (user_id,))
    res = c.fetchone()
    conn.close()
    return res[0] if res else "NEW"

def check_key_validity(user_id):
    """Kiểm tra xem user có key còn hạn hay không"""
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT activated_at, duration FROM licenses WHERE user_id = ? ORDER BY activated_at DESC LIMIT 1", (user_id,))
    data = c.fetchone()
    conn.close()
    
    if data:
        start_time = datetime.strptime(data[0], "%Y-%m-%d %H:%M:%S")
        if datetime.now() - start_time < timedelta(hours=data[1]):
            return True, data[1] - (datetime.now() - start_time).total_seconds() / 3600
    return False, 0

# ================= GIAO DIỆN ADMIN (DASHBOARD) =================

async def send_approval_request(context, user_id, username):
    """Gửi nút Duyệt/Chặn cho Admin"""
    keyboard = [
        [
            InlineKeyboardButton("👑 Duyệt VIP (Vĩnh viễn)", callback_data=f"set_vip_{user_id}"),
            InlineKeyboardButton("⛔ Chặn (Ban)", callback_data=f"set_ban_{user_id}")
        ],
        [InlineKeyboardButton("👁️ Xem hồ sơ", callback_data=f"view_{user_id}")]
    ]
    await context.bot.send_message(
        chat_id=ADMIN_ID,
        text=f"🔔 **KHÁCH MỚI:** {username}\n🆔 ID: `{user_id}`\n\nHọ đang đợi ngoài cửa, sếp tính sao?",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )

async def admin_dashboard(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Lệnh /admin"""
    if update.effective_user.id != ADMIN_ID: return
    
    keyboard = [
        [InlineKeyboardButton("📊 Thống kê User", callback_data="stats"),
         InlineKeyboardButton("🔑 Kho Key", callback_data="key_stats")],
        [InlineKeyboardButton("📝 Hướng dẫn Nạp Key", callback_data="guide_key")]
    ]
    await update.message.reply_text("🎛️ **ADMIN DASHBOARD**", reply_markup=InlineKeyboardMarkup(keyboard))

# ================= XỬ LÝ SỰ KIỆN NÚT BẤM =================
async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    conn = sqlite3.connect(DB_NAME)

    if data.startswith("set_vip_"):
        uid = int(data.split("_")[2])
        conn.execute("INSERT OR REPLACE INTO users (user_id, status) VALUES (?, 'VIP')", (uid,))
        conn.commit()
        await query.edit_message_text(f"✅ Đã duyệt VIP cho ID: {uid}")
        try: await context.bot.send_message(uid, "🎉 **Chúc mừng!** Admin đã duyệt bạn lên VIP.")
        except: pass

    elif data.startswith("set_ban_"):
        uid = int(data.split("_")[2])
        conn.execute("INSERT OR REPLACE INTO users (user_id, status) VALUES (?, 'BANNED')", (uid,))
        conn.commit()
        await query.edit_message_text(f"⛔ Đã CHẶN ID: {uid}")

    elif data == "stats":
        c = conn.cursor()
        total = c.execute("SELECT count(*) FROM users").fetchone()[0]
        vips = c.execute("SELECT count(*) FROM users WHERE status='VIP'").fetchone()[0]
        await query.edit_message_text(f"📊 **Thống kê:**\n- Tổng user: {total}\n- Số lượng VIP: {vips}")

    elif data == "guide_key":
        await query.edit_message_text(
            "📝 **CÁCH NẠP KEY:**\nGõ lệnh: `/nap <KEY> <GIỜ>`\n\nVí dụ:\n`/nap VIP1 24` (Dùng 1 ngày)\n`/nap TEST 1` (Dùng 1 tiếng)",
            parse_mode='Markdown'
        )
    
    conn.close()

# ================= CÁC LỆNH CHỨC NĂNG =================

async def add_key(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin nạp key: /nap KEY 24"""
    if update.effective_user.id != ADMIN_ID: return
    try:
        key = context.args[0]
        hours = int(context.args[1]) if len(context.args) > 1 else 24
        conn = sqlite3.connect(DB_NAME)
        try:
            conn.execute("INSERT INTO licenses (key_text, status, duration) VALUES (?, 0, ?)", (key, hours))
            conn.commit()
            await update.message.reply_text(f"✅ Đã nạp: `{key}` ({hours}h)", parse_mode='Markdown')
        except: await update.message.reply_text("⚠️ Key này đã có rồi!")
        conn.close()
    except: await update.message.reply_text("⚠️ Sai. Ví dụ: `/nap KEYVIP 24`")

async def activate_key(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Khách nhập key: /kichhoat KEY"""
    uid = update.effective_user.id
    status = get_user_status(uid)

    if status == "BANNED":
        await update.message.reply_text("⛔ Bạn bị cấm vĩnh viễn.")
        return
    if status == "VIP":
        await update.message.reply_text("😎 Bạn là VIP rồi, không cần nhập key.")
        return

    try:
        key_in = context.args[0]
        conn = sqlite3.connect(DB_NAME)
        c = conn.cursor()
        c.execute("SELECT status, duration FROM licenses WHERE key_text = ?", (key_in,))
        row = c.fetchone()

        if not row:
            await update.message.reply_text("❌ Key không tồn tại.")
        elif row[0] == 1:
            await update.message.reply_text("⛔ Key này đã được sử dụng.")
        else:
            now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            c.execute("UPDATE licenses SET status=1, user_id=?, activated_at=? WHERE key_text=?", (uid, now, key_in))
            # Cập nhật user thành NORMAL
            c.execute("INSERT OR REPLACE INTO users (user_id, name, status) VALUES (?, 'User', 'NORMAL')", (uid,))
            conn.commit()
            await update.message.reply_text(f"🎉 Kích hoạt thành công! Thời hạn: {row[1]} giờ.")
        conn.close()
    except: await update.message.reply_text("⚠️ Hãy nhập: `/kichhoat KEY_CUA_BAN`", parse_mode='Markdown')

# ================= XỬ LÝ TIN NHẮN CHÍNH (CỐT LÕI) =================
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    uid = user.id
    status = get_user_status(uid)

    # 1. NGƯỜI LẠ (NEW) -> BÁO ADMIN
    if status == "NEW":
        await update.message.reply_text("⏳ **Đang xác minh danh tính...**\nVui lòng chờ Admin phê duyệt hoặc nhập Key nếu có.", parse_mode='Markdown')
        # Lưu tạm trạng thái PENDING
        conn = sqlite3.connect(DB_NAME)
        conn.execute("INSERT INTO users (user_id, name, status) VALUES (?, ?, 'PENDING')", (uid, user.first_name))
        conn.commit()
        conn.close()
        # Gửi nút bấm cho Admin
        await send_approval_request(context, uid, user.first_name)
        return

    # 2. BANNED -> CHẶN
    if status == "BANNED":
        return # Im lặng tuyệt đối

    # 3. KIỂM TRA QUYỀN SỬ DỤNG
    is_allowed = False
    
    if status == "VIP":
        is_allowed = True
    else:
        # Nếu là PENDING hoặc NORMAL -> Kiểm tra Key
        has_key, hours_left = check_key_validity(uid)
        if has_key:
            is_allowed = True
        else:
            await update.message.reply_text("🔒 **Vui lòng nhập Key để tiếp tục.**\nCú pháp: `/kichhoat KEY`\nHoặc liên hệ Admin để mua.", parse_mode='Markdown')
            return

    # 4. NẾU ĐƯỢC PHÉP -> CHẠY LOGIC CHÍNH
    if is_allowed:
        msg = update.message.text
        # [CHỖ NÀY VIẾT CODE XỬ LÝ CỦA BOT]
        # Ví dụ:
        await update.message.reply_text(f"🤖 Bot trả lời: {msg}")

# ================= CHẠY CHƯƠNG TRÌNH =================
if __name__ == '__main__':
    init_db()
    app = ApplicationBuilder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler('admin', admin_dashboard))
    app.add_handler(CommandHandler('nap', add_key))
    app.add_handler(CommandHandler('kichhoat', activate_key))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(MessageHandler(filters.TEXT & (~filters.COMMAND), handle_message))

    print("🤖 Boss Tele đang chạy...")
    app.run_polling()
