#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Bot Dana Kaget & Quiz Multi-Winner
Fitur:
- Claim dana kaget (1x/user, dengan limit total)
- Quiz dengan jumlah pemenang fleksibel
- Reset otomatis saat ganti link = sesi baru
- Riwayat & statistik untuk admin
"""
import logging
import sqlite3
import asyncio
from telegram import (
    Update,
    ReplyKeyboardMarkup,
    KeyboardButton
)
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters
)

# ================= CONFIG =================
BOT_TOKEN = "8213759051:AAEcKL97hPsqfVNAMh6mM4vldlAa_8bxWU0"
DB_PATH = "bot.db"

# ================= LOGGING =================
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# ================= DATABASE =================
def db():
    return sqlite3.connect(DB_PATH)

def init_db():
    con = db()
    cur = con.cursor()

    # Admins
    cur.execute("""
    CREATE TABLE IF NOT EXISTS admins (
        user_id INTEGER PRIMARY KEY
    )
    """)

    # Settings
    cur.execute("""
    CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT
    )
    """)
    cur.execute("INSERT OR IGNORE INTO settings VALUES ('silent', 'off')")
    cur.execute("INSERT OR IGNORE INTO settings VALUES ('delete_delay', '5')")

    # Dana Kaget Config
    cur.execute("""
    CREATE TABLE IF NOT EXISTS kaget_config (
        id INTEGER PRIMARY KEY CHECK (id = 1),
        link TEXT NOT NULL,
        claim_limit INTEGER DEFAULT 0,
        claimed_count INTEGER DEFAULT 0
    )
    """)
    cur.execute("INSERT OR IGNORE INTO kaget_config (id, link, claim_limit) VALUES (1, 'https://example.com/dana-kaget', 0)")

    # Tabel untuk lacak siapa yang sudah claim (1x/user)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS claims (
        user_id INTEGER PRIMARY KEY,
        claimed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # Quiz dengan multi-winner
    cur.execute("""
    CREATE TABLE IF NOT EXISTS quiz (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        answer TEXT NOT NULL,
        active INTEGER DEFAULT 0,
        winner_limit INTEGER DEFAULT 1,
        winner_count INTEGER DEFAULT 0
    )
    """)

    # Riwayat quiz
    cur.execute("""
    CREATE TABLE IF NOT EXISTS quiz_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        answer TEXT NOT NULL,
        winner_id INTEGER,
        winner_username TEXT,
        finished_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    con.commit()
    con.close()

# ================= HELPERS =================
def is_admin(user_id: int) -> bool:
    con = db()
    cur = con.cursor()
    cur.execute("SELECT 1 FROM admins WHERE user_id=?", (user_id,))
    r = cur.fetchone()
    con.close()
    return r is not None

def get_setting(key):
    con = db()
    cur = con.cursor()
    cur.execute("SELECT value FROM settings WHERE key=?", (key,))
    v = cur.fetchone()
    con.close()
    return v[0] if v else None

def set_setting(key, value):
    con = db()
    cur = con.cursor()
    cur.execute("UPDATE settings SET value=? WHERE key=?", (value, key))
    con.commit()
    con.close()

def get_quiz():
    con = db()
    cur = con.cursor()
    cur.execute("SELECT id, answer, winner_limit, winner_count FROM quiz WHERE active=1 LIMIT 1")
    q = cur.fetchone()
    con.close()
    return q

# ================= MENU =================
def main_menu(admin=False):
    rows = [
        [KeyboardButton("\U0001F3AF Claim Dana Kaget")]
    ]
    if admin:
        rows.extend([
            [KeyboardButton("\U0001F527 Atur Link")],
            [KeyboardButton("\U0001F464 Add Admin")],
            [KeyboardButton("\U0001F507 Silent Mode")],
            [KeyboardButton("\U0001F4CA Statistik")],
            [KeyboardButton("\U00002795 Add Quiz")],
            [KeyboardButton("\U0001F5D1 Delete Quiz")],
            [KeyboardButton("\U0001F3C6 Riwayat Quiz")],
        ])
    return ReplyKeyboardMarkup(rows, resize_keyboard=True)

# ================= START =================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    await update.message.reply_text(
        "\U0001F44B SELAMAT DATANG!\nKlik tombol di bawah untuk claim dana kaget.",
        reply_markup=main_menu(is_admin(uid))
    )

# ================= CLAIM DANA KAGET =================
async def handle_claim_dana_kaget(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id

    con = db()
    cur = con.cursor()

    # Cek apakah user sudah pernah claim
    cur.execute("SELECT 1 FROM claims WHERE user_id = ?", (uid,))
    if cur.fetchone():
        con.close()
        await update.message.reply_text("\u26A0 Anda sudah pernah claim dana kaget!")
        return

    # Ambil konfigurasi
    cur.execute("SELECT link, claim_limit, claimed_count FROM kaget_config WHERE id=1")
    row = cur.fetchone()
    if not row:
        con.close()
        await update.message.reply_text("\U0001F6AB Dana kaget belum diatur.")
        return

    link, limit, claimed = row
    if limit > 0 and claimed >= limit:
        con.close()
        await update.message.reply_text("\u274C Kuota dana kaget sudah habis!")
        return

    # Simpan claim
    cur.execute("INSERT INTO claims (user_id) VALUES (?)", (uid,))
    cur.execute("UPDATE kaget_config SET claimed_count = claimed_count + 1 WHERE id = 1")
    con.commit()
    con.close()

    # Kirim link ke DM
    try:
        await context.bot.send_message(uid, f"\U0001F389 Dana Kaget:\n{link}")
    except Exception as e:
        logger.warning(f"Gagal kirim DM ke {uid}: {e}")
        await update.message.reply_text(
            "\U0001F6AB Gagal mengirim link. Pastikan Anda memulai chat pribadi dengan bot ini!"
        )
        return

    if get_setting("silent") == "off":
        msg = await update.message.reply_text("\U0001F4E9 Cek pesan pribadi Anda!")
        await asyncio.sleep(int(get_setting("delete_delay")))
        await msg.delete()

# ================= ADMIN: ATUR LINK =================
async def handle_atur_link(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("\U0001F6AB Akses ditolak.")
        return
    context.user_data['admin_step'] = 'waiting_link'
    await update.message.reply_text(
        "\U0001F527 Kirim link dana kaget:\n"
        "(Contoh: https://bit.ly/dana-kaget)\n\n"
        "Ketik /cancel untuk batal."
    )

# ================= ADMIN: ADD QUIZ =================
async def handle_add_quiz(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("\U0001F6AB Akses ditolak.")
        return
    context.user_data['admin_step'] = 'waiting_quiz_answer'
    await update.message.reply_text(
        "\U00002795 Kirim jawaban quiz:\n"
        "(Contoh: jakarta)\n\n"
        "Ketik /cancel untuk batal."
    )

# ================= ADMIN: CANCEL =================
async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text("\u274C Proses dibatalkan.")

# ================= ADMIN: ADD ADMIN =================
async def handle_add_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("\U0001F6AB Akses ditolak.")
        return
    await update.message.reply_text(
        "\U0001F464 CARA TAMBAH ADMIN:\n"
        "Kirim perintah:\n/addadmin USER_ID\n\n"
        "\u2757 Cek USER_ID via @userinfobot"
    )

async def add_admin_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("\U0001F6AB Akses ditolak.")
        return
    if not context.args:
        await update.message.reply_text("Gunakan: /addadmin USER_ID")
        return
    try:
        uid = int(context.args[0])
        con = db()
        cur = con.cursor()
        cur.execute("INSERT OR IGNORE INTO admins VALUES (?)", (uid,))
        con.commit()
        con.close()
        await update.message.reply_text(f"\U0001F464 User {uid} ditambahkan sebagai admin.")
    except ValueError:
        await update.message.reply_text("\u274C User ID harus angka.")

# ================= ADMIN: SILENT MODE =================
async def handle_silent_mode(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("\U0001F6AB Akses ditolak.")
        return
    current = get_setting("silent")
    new_state = "on" if current == "off" else "off"
    set_setting("silent", new_state)
    await update.message.reply_text(f"\U0001F507 Silent Mode: {new_state.upper()}")

# ================= ADMIN: STATISTIK =================
async def handle_statistik(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("\U0001F6AB Akses ditolak.")
        return
    con = db()
    cur = con.cursor()
    cur.execute("SELECT COUNT(*) FROM admins")
    total_admins = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM quiz_history")
    total_winners = cur.fetchone()[0]
    cur.execute("SELECT link, claim_limit, claimed_count FROM kaget_config WHERE id=1")
    link, limit, claimed = cur.fetchone()
    cur.execute("SELECT COUNT(*) FROM claims")
    total_claims = cur.fetchone()[0]
    con.close()
    silent = get_setting("silent")
    limit_str = "Unlimited" if limit == 0 else f"{claimed}/{limit}"
    await update.message.reply_text(
        "\U0001F4CA STATISTIK BOT:\n\n"
        f"\U0001F464 Total Admin: {total_admins}\n"
        f"\U0001F3C6 Total Quiz Selesai: {total_winners}\n"
        f"\U0001F517 Dana Kaget: {limit_str}\n"
        f"\U0001F4CC Total Claim: {total_claims}\n"
        f"\U0001F507 Silent Mode: {silent.upper()}"
    )

# ================= ADMIN: DELETE QUIZ =================
async def handle_delete_quiz(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("\U0001F6AB Akses ditolak.")
        return
    await update.message.reply_text(
        "\U0001F5D1 CARA HENTIKAN QUIZ:\n"
        "Kirim perintah:\n/quizstop\n\n"
        "\u2757 Perintah ini akan menghentikan quiz aktif."
    )

# ================= ADMIN: RIWAYAT QUIZ =================
async def handle_riwayat_quiz(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("\U0001F6AB Akses ditolak.")
        return
    con = db()
    cur = con.cursor()
    cur.execute("""
        SELECT answer, winner_username, finished_at
        FROM quiz_history
        ORDER BY finished_at DESC
        LIMIT 10
    """)
    rows = cur.fetchall()
    con.close()
    if not rows:
        await update.message.reply_text("\U0001F622 Belum ada quiz yang selesai.")
        return
    msg = "\U0001F3C6 RIWAYAT QUIZ (10 terbaru):\n\n"
    for i, (answer, winner, time) in enumerate(rows, 1):
        date_str = time.split(" ")[0] if time else "N/A"
        msg += f"{i}. Jawaban: {answer.upper()}\n   Pemenang: {winner}\n   Tanggal: {date_str}\n\n"
    await update.message.reply_text(msg)

# ================= QUIZ STOP =================
async def quiz_stop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("\U0001F6AB Akses ditolak.")
        return
    con = db()
    cur = con.cursor()
    cur.execute("UPDATE quiz SET active=0")
    con.commit()
    con.close()
    await update.message.reply_text("\U0001F6D1 Quiz dihentikan")

# ================= UTAMA: SATU HANDLER TEKS =================
async def handle_text_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    text = update.message.text.strip()

    # --- Input admin ---
    if is_admin(user_id):
        step = context.user_data.get('admin_step')
        if step == 'waiting_link':
            if not text.startswith(("http://", "https://")):
                await update.message.reply_text("\u274C Bukan URL valid. Kirim ulang atau /cancel")
                return
            context.user_data['temp_link'] = text
            context.user_data['admin_step'] = 'waiting_limit'
            await update.message.reply_text(
                "\U0001F4C8 Berapa limit orang yang bisa claim?\n"
                "(Ketik angka, contoh: 100)\n"
                "Ketik 0 untuk unlimited.\n\n"
                "/cancel untuk batal."
            )
            return

        elif step == 'waiting_limit':
            try:
                limit = int(text)
                if limit < 0:
                    raise ValueError
            except ValueError:
                await update.message.reply_text("\u274C Masukkan angka valid (=0).")
                return

            link = context.user_data.get('temp_link')
            if not link:
                await update.message.reply_text("\u26A0 Error: link hilang. Ulangi dari awal.")
                context.user_data.clear()
                return

            con = db()
            cur = con.cursor()
            # ?? RESET SESI BARU: hapus semua claim sebelumnya
            cur.execute("DELETE FROM claims")
            cur.execute("""
                UPDATE kaget_config 
                SET link = ?, claim_limit = ?, claimed_count = 0 
                WHERE id = 1
            """, (link, limit))
            con.commit()
            con.close()
            context.user_data.clear()
            status = "unlimited" if limit == 0 else f"{limit} orang"
            await update.message.reply_text(f"\u2705 Link dana kaget diperbarui!\nLimit: {status}")
            return

        elif step == 'waiting_quiz_answer':
            if not text:
                await update.message.reply_text("\u274C Jawaban tidak boleh kosong. /cancel untuk batal")
                return
            context.user_data['temp_quiz_answer'] = text.lower().strip()
            context.user_data['admin_step'] = 'waiting_winner_limit'
            await update.message.reply_text(
                "\U0001F3C6 Berapa jumlah pemenang?\n"
                "(Ketik angka, contoh: 3)\n"
                "Ketik 0 untuk unlimited (tidak disarankan)."
            )
            return

        elif step == 'waiting_winner_limit':
            try:
                limit = int(text)
                if limit < 0:
                    raise ValueError
                if limit == 0:
                    limit = 999999
            except ValueError:
                await update.message.reply_text("\u274C Masukkan angka valid (=1).")
                return

            ans = context.user_data.get('temp_quiz_answer')
            if not ans:
                await update.message.reply_text("\u26A0 Error: jawaban hilang. Ulangi dari awal.")
                context.user_data.clear()
                return

            con = db()
            cur = con.cursor()
            cur.execute("UPDATE quiz SET active=0")
            cur.execute("""
                INSERT INTO quiz (answer, active, winner_limit, winner_count)
                VALUES (?, 1, ?, 0)
            """, (ans, limit))
            con.commit()
            con.close()
            context.user_data.clear()
            display_limit = "Unlimited" if limit == 999999 else str(limit)
            await update.message.reply_text(f"\U0001F9E0 Quiz aktif!\nJawaban: {ans.upper()}\nJumlah pemenang: {display_limit}")
            return

    # --- Cek jawaban quiz ---
    quiz = get_quiz()
    if quiz:
        qid, correct_ans, winner_limit, winner_count = quiz
        if text.lower().strip() == correct_ans:
            if winner_count >= winner_limit:
                return

            winner = update.effective_user
            winner_id = winner.id
            username = winner.username or f"ID{winner_id}"

            con = db()
            cur = con.cursor()
            cur.execute(
                "INSERT INTO quiz_history (answer, winner_id, winner_username) VALUES (?, ?, ?)",
                (correct_ans, winner_id, username)
            )
            cur.execute("UPDATE quiz SET winner_count = winner_count + 1 WHERE id = ?", (qid,))
            con.commit()
            con.close()

            mention = f"@{winner.username}" if winner.username else f"<a href='tg://user?id={winner_id}'>User</a>"
            await update.message.reply_text(
                "\U0001F389 PEMENANG QUIZ!\n"
                f"\U0001F464 {mention}\n"
                f"\u2705 Jawaban: {correct_ans.upper()}\n\n"
                "\U0001F4E9 Silakan DM admin @rar12_02 untuk mengklaim reward.",
                parse_mode="HTML"
            )
            return

    # --- Abaikan lainnya ---
    return

# ================= ERROR HANDLER =================
async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
    logger.error("Exception:", exc_info=context.error)

# ================= MAIN =================
def main():
    init_db()
    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("addadmin", add_admin_cmd))
    app.add_handler(CommandHandler("quizstop", quiz_stop))
    app.add_handler(CommandHandler("cancel", cancel))

    app.add_handler(MessageHandler(filters.Text(["\U0001F3AF Claim Dana Kaget"]), handle_claim_dana_kaget))
    app.add_handler(MessageHandler(filters.Text(["\U0001F527 Atur Link"]), handle_atur_link))
    app.add_handler(MessageHandler(filters.Text(["\U0001F464 Add Admin"]), handle_add_admin))
    app.add_handler(MessageHandler(filters.Text(["\U0001F507 Silent Mode"]), handle_silent_mode))
    app.add_handler(MessageHandler(filters.Text(["\U0001F4CA Statistik"]), handle_statistik))
    app.add_handler(MessageHandler(filters.Text(["\U00002795 Add Quiz"]), handle_add_quiz))
    app.add_handler(MessageHandler(filters.Text(["\U0001F5D1 Delete Quiz"]), handle_delete_quiz))
    app.add_handler(MessageHandler(filters.Text(["\U0001F3C6 Riwayat Quiz"]), handle_riwayat_quiz))

    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text_input))

    app.add_error_handler(error_handler)
    app.run_polling()

if __name__ == "__main__":
    main()