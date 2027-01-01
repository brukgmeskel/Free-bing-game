import os, sqlite3, random, threading, json
from datetime import datetime, timezone
from flask import Flask, jsonify, request, send_from_directory, abort
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, ContextTypes, CallbackQueryHandler

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, "bingo.db")
TOKEN = os.getenv("BOT_TOKEN", "").strip()
DASHBOARD_KEY = os.getenv("DASHBOARD_KEY", "").strip()
PORT = int(os.getenv("PORT", "8080"))
app = Flask(__name__, static_folder="static")

def now():
    return datetime.now(timezone.utc).isoformat()

def db():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c

def init_db():
    with db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS players(
            telegram_id INTEGER PRIMARY KEY, username TEXT, first_name TEXT,
            joined_at TEXT NOT NULL, points INTEGER NOT NULL DEFAULT 0)""")
        c.execute("""CREATE TABLE IF NOT EXISTS games(
            id INTEGER PRIMARY KEY AUTOINCREMENT, status TEXT NOT NULL,
            created_at TEXT NOT NULL, started_at TEXT, ended_at TEXT,
            called_numbers TEXT NOT NULL DEFAULT '')""")
        c.execute("""CREATE TABLE IF NOT EXISTS cards(
            id INTEGER PRIMARY KEY AUTOINCREMENT, game_id INTEGER NOT NULL,
            telegram_id INTEGER NOT NULL, numbers TEXT NOT NULL,
            UNIQUE(game_id,telegram_id))""")
        c.execute("""CREATE TABLE IF NOT EXISTS winners(
            id INTEGER PRIMARY KEY AUTOINCREMENT, game_id INTEGER NOT NULL,
            telegram_id INTEGER NOT NULL, won_at TEXT NOT NULL,
            UNIQUE(game_id,telegram_id))""")

def active_game(c):
    return c.execute("SELECT * FROM games WHERE status IN ('open','running') ORDER BY id DESC LIMIT 1").fetchone()

def make_card():
    cols = [random.sample(range(lo, hi + 1), 5)
            for lo, hi in [(1,15),(16,30),(31,45),(46,60),(61,75)]]
    grid = [[cols[x][y] for x in range(5)] for y in range(5)]
    grid[2][2] = 0
    return grid

def player_register(user):
    with db() as c:
        c.execute("""INSERT INTO players(telegram_id,username,first_name,joined_at)
                     VALUES(?,?,?,?) ON CONFLICT(telegram_id) DO UPDATE SET
                     username=excluded.username, first_name=excluded.first_name""",
                  (user.id, user.username, user.first_name, now()))

def is_winner(grid, called):
    # Any complete row, column, or either diagonal; center FREE counts.
    marked = [[grid[r][col] == 0 or grid[r][col] in called for col in range(5)] for r in range(5)]
    if any(all(row) for row in marked):
        return True
    if any(all(marked[r][col] for r in range(5)) for col in range(5)):
        return True
    if all(marked[i][i] for i in range(5)) or all(marked[i][4-i] for i in range(5)):
        return True
    return False

def format_card(grid):
    lines = [" B    I    N    G    O"]
    for row in grid:
        lines.append(" ".join("FREE" if n == 0 else f"{n:02d}" for n in row))
    return "\n".join(lines)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    player_register(update.effective_user)
    keyboard = [[InlineKeyboardButton("🎟 Get my card", callback_data="card")],
                [InlineKeyboardButton("📊 Game status", callback_data="status")],
                [InlineKeyboardButton("🏆 Leaderboard", callback_data="top")]]
    await update.effective_message.reply_text(
        "Welcome to Free Bingo!\nThis is a free-play game with non-redeemable points only. No deposits, bets, or cash prizes.",
        reply_markup=InlineKeyboardMarkup(keyboard))

async def card_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    u = update.effective_user
    player_register(u)
    with db() as c:
        g = active_game(c)
        if not g:
            msg = "There is no open game right now."
        else:
            row = c.execute("SELECT numbers FROM cards WHERE game_id=? AND telegram_id=?",
                            (g["id"], u.id)).fetchone()
            if row:
                grid = json.loads(row["numbers"])
            else:
                grid = make_card()
                c.execute("INSERT INTO cards(game_id,telegram_id,numbers) VALUES(?,?,?)",
                          (g["id"], u.id, json.dumps(grid)))
            msg = f"Game #{g['id']} card:\n<pre>{format_card(grid)}</pre>\nWhen you complete a line, use /bingo."
    await update.effective_message.reply_text(msg, parse_mode="HTML")

async def status_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    with db() as c:
        g = active_game(c)
        if not g:
            msg = "No active game."
        else:
            n = c.execute("SELECT COUNT(*) n FROM cards WHERE game_id=?", (g["id"],)).fetchone()["n"]
            called = [x for x in g["called_numbers"].split(",") if x]
            msg = f"Game #{g['id']} — {g['status']}\nPlayers with cards: {n}\nNumbers called: {len(called)}"
    await update.effective_message.reply_text(msg)

async def bingo_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    u = update.effective_user
    with db() as c:
        g = c.execute("SELECT * FROM games WHERE status='running' ORDER BY id DESC LIMIT 1").fetchone()
        if not g:
            msg = "There is no running game."
        else:
            row = c.execute("SELECT numbers FROM cards WHERE game_id=? AND telegram_id=?",
                            (g["id"], u.id)).fetchone()
            if not row:
                msg = "You do not have a card in this game. Use /card first."
            else:
                called = [int(x) for x in g["called_numbers"].split(",") if x]
                grid = json.loads(row["numbers"])
                if is_winner(grid, set(called)):
                    cur = c.execute("INSERT OR IGNORE INTO winners(game_id,telegram_id,won_at) VALUES(?,?,?)",
                                    (g["id"], u.id, now()))
                    if cur.rowcount:
                        c.execute("UPDATE players SET points=points+10 WHERE telegram_id=?", (u.id,))
                        msg = "🎉 Bingo verified! You earned 10 non-redeemable game points."
                    else:
                        msg = "Your Bingo was already recorded."
                else:
                    msg = "Not yet! Your card does not have a completed row, column, or diagonal using the called numbers."
    await update.effective_message.reply_text(msg)

async def leaderboard_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    with db() as c:
        rows = c.execute("SELECT first_name,username,points FROM players ORDER BY points DESC,joined_at LIMIT 10").fetchall()
    if not rows:
        msg = "No players yet."
    else:
        msg = "🏆 Free-play leaderboard\n" + "\n".join(
            f"{i+1}. {(r['first_name'] or r['username'] or 'Player')[:25]} — {r['points']} pts"
            for i,r in enumerate(rows))
    await update.effective_message.reply_text(msg)

async def button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    if q.data == "card":
        await card_cmd(update, context)
    elif q.data == "status":
        await status_cmd(update, context)
    elif q.data == "top":
        await leaderboard_cmd(update, context)

def dashboard_auth():
    if not DASHBOARD_KEY:
        abort(503, "Dashboard key is not configured.")
    supplied = request.headers.get("X-Dashboard-Key", "")
    if supplied != DASHBOARD_KEY:
        abort(401)

@app.get("/")
def home():
    return send_from_directory("static", "index.html")

@app.get("/api/status")
def public_status():
    with db() as c:
        g = active_game(c)
        if not g:
            return jsonify(active=False)
        n = c.execute("SELECT COUNT(*) n FROM cards WHERE game_id=?", (g["id"],)).fetchone()["n"]
        return jsonify(active=True, game_id=g["id"], status=g["status"], players=n,
                       called=[int(x) for x in g["called_numbers"].split(",") if x])

@app.get("/api/admin/summary")
def summary():
    dashboard_auth()
    with db() as c:
        players = c.execute("SELECT COUNT(*) n FROM players").fetchone()["n"]
        g = c.execute("SELECT * FROM games ORDER BY id DESC LIMIT 1").fetchone()
        winners = c.execute("""SELECT w.telegram_id,p.first_name,p.username,w.won_at
                               FROM winners w LEFT JOIN players p ON p.telegram_id=w.telegram_id
                               ORDER BY w.id DESC LIMIT 20""").fetchall()
        top = c.execute("SELECT first_name,username,points FROM players ORDER BY points DESC LIMIT 10").fetchall()
        return jsonify(players=players, latest_game=dict(g) if g else None,
            winners=[dict(x) for x in winners], leaderboard=[dict(x) for x in top])

@app.post("/api/admin/game")
def game_action():
    dashboard_auth()
    action = (request.json or {}).get("action")
    with db() as c:
        g = active_game(c)
        if action == "create":
            if g: return jsonify(error="An active game already exists."), 409
            cur = c.execute("INSERT INTO games(status,created_at) VALUES('open',?)", (now(),))
            return jsonify(ok=True, game_id=cur.lastrowid)
        if not g: return jsonify(error="No active game."), 404
        if action == "start":
            c.execute("UPDATE games SET status='running',started_at=? WHERE id=?", (now(),g["id"]))
        elif action == "draw":
            if g["status"] != "running": return jsonify(error="Start the game first."), 400
            called = [int(x) for x in g["called_numbers"].split(",") if x]
            remaining = [n for n in range(1,76) if n not in called]
            if not remaining: return jsonify(error="All numbers have been called."), 400
            number = random.choice(remaining); called.append(number)
            c.execute("UPDATE games SET called_numbers=? WHERE id=?", (",".join(map(str,called)),g["id"]))
            return jsonify(ok=True, number=number, called=called)
        elif action == "end":
            c.execute("UPDATE games SET status='ended',ended_at=? WHERE id=?", (now(),g["id"]))
        else:
            return jsonify(error="Unknown action."), 400
    return jsonify(ok=True)

def main():
    init_db()
    if not TOKEN: raise SystemExit("Set BOT_TOKEN environment variable first.")
    threading.Thread(target=lambda: app.run(host="127.0.0.1",port=PORT,debug=False,use_reloader=False),daemon=True).start()
    bot = Application.builder().token(TOKEN).build()
    bot.add_handler(CommandHandler("start",start))
    bot.add_handler(CommandHandler("card",card_cmd))
    bot.add_handler(CommandHandler("status",status_cmd))
    bot.add_handler(CommandHandler("bingo",bingo_cmd))
    bot.add_handler(CommandHandler("top",leaderboard_cmd))
    bot.add_handler(CommandHandler("help",start))
    bot.add_handler(CallbackQueryHandler(button))
    print(f"Bot and local dashboard running at http://127.0.0.1:{PORT}")
    bot.run_polling()

if __name__ == "__main__":
    main()
