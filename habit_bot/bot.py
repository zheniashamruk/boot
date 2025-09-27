import logging
from datetime import datetime, timedelta
from telegram import Update, ReplyKeyboardMarkup, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import (
    Application, CommandHandler, MessageHandler, filters, 
    ConversationHandler, CallbackQueryHandler, ContextTypes
)
from config import BOT_TOKEN
import db

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)

WAITING_FOR_HABIT_NAME = 1
CHOOSING_HABIT_TO_MARK = 2
CHOOSING_HABIT_FOR_CALENDAR = 3
CONFIRM_CLEAR_ALL = 4

def generate_pretty_calendar(user_id, habit_id=None, days_back=30):
    end_date = datetime.now().date()
    start_date = end_date - timedelta(days=days_back - 1)
    trained_dates = {row[0]: row[1] for row in db.get_trained_dates(user_id, habit_id, start_date.isoformat(), end_date.isoformat())}
    weekdays_ru = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
    calendar = "<b>Календарь (30 дней):</b>\n"
    calendar += " ".join(weekdays_ru) + "\n"

    # Найти первый понедельник
    cal_start = start_date
    while cal_start.weekday() != 0:
        cal_start -= timedelta(days=1)
    # Генерируем строки недель
    current = cal_start
    while current <= end_date:
        week = ""
        for _ in range(7):
            if current < start_date or current > end_date:
                week += "⬜"
            else:
                date_str = current.isoformat()
                if date_str in trained_dates:
                    mark = trained_dates[date_str]
                    emoji = {"green": "🟢", "yellow": "🟡", "red": "🔴"}.get(mark, "🟢")
                else:
                    emoji = "⚪" if current > datetime.now().date() else "⚫"
                week += emoji
            current += timedelta(days=1)
        calendar += week + "\n"
    calendar += "\n🟢 — выполнил  🟡 — 50/50  🔴 — пропуск  ⚫ — пропущено  ⚪ — будущее  ⬜ — вне диапазона"
    return calendar

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    db.add_user(user.id, user.username)
    keyboard = [
        ["🎯 Создать привычку"],
        ["✅ Отметить сегодня", "📊 Статистика"],
        ["📅 Календарь", "🔥 Текущая серия"],
        ["🗑️ Очистить все привычки", "🗑️ Удалить привычку"]
    ]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
    await update.message.reply_text(
        f"Привет, {user.first_name}! 👋\n"
        "Я помогу тебе отслеживать привычки!\n\n"
        "Выбери действие:",
        reply_markup=reply_markup
    )

async def create_habit(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Как назовем твою привычку? Например: 'Спорт', 'Чтение', 'Ранний подъем'")
    return WAITING_FOR_HABIT_NAME

async def save_habit_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    habit_name = update.message.text
    user_id = update.effective_user.id
    db.add_habit(user_id, habit_name)
    await update.message.reply_text(f"✅ Привычка '{habit_name}' создана! Теперь можно отмечать выполнение.")
    return ConversationHandler.END

async def clear_all_habits(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    habits_count = db.count_habits(user_id)
    if habits_count == 0:
        await update.message.reply_text("❌ У тебя пока нет привычек для очистки.")
        return
    keyboard = [
        [InlineKeyboardButton("✅ Да, очистить все", callback_data="confirm_clear")],
        [InlineKeyboardButton("❌ Нет, отменить", callback_data="cancel_clear")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(
        f"⚠️ <b>ВНИМАНИЕ!</b>\n\n"
        f"Ты собираешься удалить все свои привычки ({habits_count} шт.) и всю статистику.\n"
        f"Это действие нельзя отменить!\n\n"
        f"Точно хочешь очистить всё?",
        reply_markup=reply_markup,
        parse_mode="HTML"
    )
    return CONFIRM_CLEAR_ALL

async def handle_clear_confirmation(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    if query.data == "cancel_clear":
        await query.edit_message_text("❌ Очистка отменена. Данные сохранены.")
        return ConversationHandler.END
    db.clear_habits(user_id)
    await query.edit_message_text("✅ Все привычки и статистика успешно очищены! Можно начать заново. 🚀")
    return ConversationHandler.END

async def choose_habit_to_delete(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    habits = db.get_habits(user_id)
    if not habits:
        await update.message.reply_text("❌ Нет привычек для удаления.")
        return
    keyboard = [[InlineKeyboardButton(name, callback_data=f"delhabit_{hid}")] for hid, name in habits]
    keyboard.append([InlineKeyboardButton("❌ Отмена", callback_data="cancel_delhabit")])
    await update.message.reply_text(
        "🗑️ <b>Выберите привычку для удаления:</b>",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="HTML"
    )

async def handle_delete_habit_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if query.data == "cancel_delhabit":
        await query.edit_message_text("Удаление отменено.")
        return
    if query.data.startswith("delhabit_"):
        habit_id = int(query.data.replace("delhabit_", ""))
        habit_name = db.get_habit_name(habit_id)
        db.delete_habit(habit_id)
        await query.edit_message_text(f"✅ Привычка <b>{habit_name}</b> удалена!", parse_mode="HTML")

async def mark_today(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    habits = db.get_habits(user_id)
    if not habits:
        await update.message.reply_text("❌ У тебя пока нет привычек. Сначала создай привычку!")
        return
    if len(habits) == 1:
        habit_id, habit_name = habits[0]
        context.user_data['selected_habit_id'] = habit_id
        context.user_data['selected_habit_name'] = habit_name
        await ask_mark_type(update, context, habit_name)
        return CHOOSING_HABIT_TO_MARK
    keyboard = [[InlineKeyboardButton(name, callback_data=f"habit_mark_{hid}")] for hid, name in habits]
    keyboard.append([InlineKeyboardButton("❌ Отмена", callback_data="cancel_mark")])
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(
        "🎯 <b>Выбери привычку для отметки:</b>",
        reply_markup=reply_markup,
        parse_mode="HTML"
    )
    return CHOOSING_HABIT_TO_MARK

async def ask_mark_type(update, context, habit_name):
    if hasattr(update, 'message'):
        message_func = update.message.reply_text
    else:
        message_func = update.edit_message_text
    keyboard = [
        [InlineKeyboardButton("🟢 Выполнил", callback_data="mark_green")],
        [InlineKeyboardButton("🟡 50/50", callback_data="mark_yellow")],
        [InlineKeyboardButton("🔴 Пропуск", callback_data="mark_red")],
        [InlineKeyboardButton("❌ Отмена", callback_data="mark_cancel")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await message_func(
        f"🎯 <b>Как прошел сегодняшний день с привычкой '{habit_name}'?</b>\n\n"
        "🟢 — выполнил\n"
        "🟡 — 50/50\n"
        "🔴 — пропуск",
        reply_markup=reply_markup,
        parse_mode="HTML"
    )

async def handle_habit_choice_mark(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if query.data == "cancel_mark":
        await query.edit_message_text("❌ Отметка отменена.")
        return ConversationHandler.END
    habit_id = int(query.data.replace("habit_mark_", ""))
    habit_name = db.get_habit_name(habit_id)
    context.user_data['selected_habit_id'] = habit_id
    context.user_data['selected_habit_name'] = habit_name
    await ask_mark_type(query, context, habit_name)
    return CHOOSING_HABIT_TO_MARK

async def handle_mark_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    today = datetime.now().date().isoformat()
    mark_type = query.data.replace("mark_", "")
    if mark_type == "cancel":
        await query.edit_message_text("❌ Отметка отменена.")
        return ConversationHandler.END
    habit_id = context.user_data.get('selected_habit_id')
    habit_name = context.user_data.get('selected_habit_name', 'привычка')
    if not habit_id:
        await query.edit_message_text("❌ Ошибка: привычка не выбрана.")
        return ConversationHandler.END
    db.add_entry(habit_id, today, mark_type)
    emoji = {"green": "🟢", "yellow": "🟡", "red": "🔴"}.get(mark_type, "🟢")
    type_text = {"green": "выполнил", "yellow": "50/50", "red": "пропуск"}
    await query.edit_message_text(f"{emoji} Привычка '<b>{habit_name}</b>' отмечена как <b>{type_text[mark_type]}</b>!", parse_mode="HTML")
    context.user_data.pop('selected_habit_id', None)
    context.user_data.pop('selected_habit_name', None)
    return ConversationHandler.END

async def choose_calendar_habit(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    habits = db.get_habits(user_id)
    if not habits:
        await update.message.reply_text("❌ У тебя пока нет привычек. Сначала создай привычку!")
        return
    keyboard = [[InlineKeyboardButton(name, callback_data=f"habit_calendar_{hid}")] for hid, name in habits]
    keyboard.append([InlineKeyboardButton("❌ Отмена", callback_data="cancel_calendar")])
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(
        "📅 <b>Выбери привычку для просмотра календаря:</b>",
        reply_markup=reply_markup,
        parse_mode="HTML"
    )
    return CHOOSING_HABIT_FOR_CALENDAR

async def handle_habit_choice_calendar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if query.data == "cancel_calendar":
        await query.edit_message_text("❌ Просмотр календаря отменен.")
        return ConversationHandler.END
    user_id = query.from_user.id
    if query.data.startswith("habit_calendar_"):
        habit_id = int(query.data.replace("habit_calendar_", ""))
        calendar = generate_pretty_calendar(user_id, habit_id)
        await query.edit_message_text(calendar, parse_mode="HTML")
        return ConversationHandler.END

async def show_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    today = datetime.now().date()
    month_ago = (today - timedelta(days=30)).isoformat()
    habits = db.get_habits(user_id)
    if not habits:
        await update.message.reply_text("У тебя пока нет привычек.")
        return
    text = "<b>📊 Статистика по каждой привычке за 30 дней:</b>\n\n"
    for habit_id, habit_name in habits:
        entries = db.get_trained_dates(user_id, habit_id, month_ago, today.isoformat())
        total = 0
        by_color = {"green": 0, "yellow": 0, "red": 0}
        max_streak = 0
        curr_streak = 0
        prev_date = None
        for date, mark in sorted(entries):
            by_color[mark] += 1
            total += 1
            if prev_date:
                days_delta = (datetime.fromisoformat(date).date() - datetime.fromisoformat(prev_date).date()).days
                if days_delta == 1 and mark in ["green", "yellow"]:
                    curr_streak += 1
                else:
                    curr_streak = 1
            else:
                curr_streak = 1
            if curr_streak > max_streak:
                max_streak = curr_streak
            prev_date = date
        percent = (total / 30) * 100
        text += (
            f"<b>• {habit_name}</b>\n"
            f"    Всего отмечено: {total}/30 ({percent:.1f}%)\n"
            f"    🟢 {by_color['green']} (выполнил), 🟡 {by_color['yellow']} (50/50), 🔴 {by_color['red']} (пропуск)\n"
            f"    🔥 Лучшая серия: {max_streak}\n"
        )
    text += "\n" + generate_pretty_calendar(user_id)
    await update.message.reply_text(text, parse_mode="HTML")

async def show_streak(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    # Общая серия по всем привычкам
    _, _, streak = db.get_stats(user_id, "1970-01-01")
    streak_text = f"""
🔥 <b>ТЕКУЩАЯ СЕРИЯ</b>

🎯 Текущая серия: <b>{streak} дней подряд</b>

"""
    if streak > 0:
        streak_text += f"💪 Так держать! Продолжай в том же духе!"
    else:
        streak_text += f"🚀 Начни новую серию сегодня!"
    await update.message.reply_text(streak_text, parse_mode="HTML")

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    if text == "🎯 Создать привычку":
        await create_habit(update, context)
    elif text == "✅ Отметить сегодня":
        await mark_today(update, context)
    elif text == "📊 Статистика":
        await show_stats(update, context)
    elif text == "🔥 Текущая серия":
        await show_streak(update, context)
    elif text == "📅 Календарь":
        await choose_calendar_habit(update, context)
    elif text == "🗑️ Очистить все привычки":
        await clear_all_habits(update, context)
    elif text == "🗑️ Удалить привычку":
        await choose_habit_to_delete(update, context)
    else:
        await update.message.reply_text("Используй кнопки для управления ботом! 📱")

async def error_handler(update, context):
    logger.error("Update caused error: %s", context.error)
    if update and getattr(update, "message", None):
        await update.message.reply_text("Произошла ошибка. Попробуйте еще раз или напишите /start.")

def main():
    db.init_database()
    application = Application.builder().token(BOT_TOKEN).build()
    conv_handler_create = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex("^🎯 Создать привычку$"), create_habit)],
        states={
            WAITING_FOR_HABIT_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, save_habit_name)]
        },
        fallbacks=[],
        per_message=False
    )
    conv_handler_mark = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex("^✅ Отметить сегодня$"), mark_today)],
        states={
            CHOOSING_HABIT_TO_MARK: [
                CallbackQueryHandler(handle_habit_choice_mark, pattern="^habit_mark_"),
                CallbackQueryHandler(handle_mark_callback, pattern="^mark_")
            ]
        },
        fallbacks=[CallbackQueryHandler(handle_mark_callback, pattern="^cancel_mark$")],
        per_message=False
    )
    conv_handler_calendar = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex("^📅 Календарь$"), choose_calendar_habit)],
        states={
            CHOOSING_HABIT_FOR_CALENDAR: [
                CallbackQueryHandler(handle_habit_choice_calendar, pattern="^habit_calendar_")
            ]
        },
        fallbacks=[CallbackQueryHandler(handle_habit_choice_calendar, pattern="^cancel_calendar$")],
        per_message=False
    )
    conv_handler_clear = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex("^🗑️ Очистить все привычки$"), clear_all_habits)],
        states={
            CONFIRM_CLEAR_ALL: [
                CallbackQueryHandler(handle_clear_confirmation, pattern="^(confirm_clear|cancel_clear)$")
            ]
        },
        fallbacks=[],
        per_message=False
    )
    application.add_handler(CommandHandler("start", start))
    application.add_handler(conv_handler_create)
    application.add_handler(conv_handler_mark)
    application.add_handler(conv_handler_calendar)
    application.add_handler(conv_handler_clear)
    application.add_handler(CallbackQueryHandler(handle_mark_callback, pattern="^mark_"))
    application.add_handler(CallbackQueryHandler(handle_delete_habit_callback, pattern="^(delhabit_|cancel_delhabit)"))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    application.add_error_handler(error_handler)
    logger.info("Бот запущен! Нажмите Ctrl+C для остановки")
    application.run_polling()

if __name__ == "__main__":
    main()