import logging
import os
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from telegram import KeyboardButton, ReplyKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

DATA_DIR = Path("data")
DB_PATH = DATA_DIR / "applications.db"

BTN_BOOK = "Записатися на консультацію"
BTN_CONTACTS = "Контакти"
BTN_BACK = "Назад"
BTN_MENU = "🏠 У меню"

CONSULT_ORAL = "Консультація усна (по телефону)"
CONSULT_WRITTEN = "Письмова консультація"
CONSULT_VIDEO = "Відео консультація"

CONTACT_VIBER = "Viber"
CONTACT_WA = "WhatsApp"
CONTACT_TG = "Telegram"

NAME, PHONE, FORMAT, ISSUE, CONTACT = range(5)
PHONE_RE = re.compile(r"^\+?[0-9\s()\-]+$")


@dataclass
class Config:
    bot_token: str
    admin_chat_id: int


def load_config() -> Config:
    load_dotenv()
    bot_token = os.getenv("BOT_TOKEN", "").strip()
    admin_chat_id_raw = os.getenv("ADMIN_CHAT_ID", "").strip()

    if not bot_token:
        raise ValueError("BOT_TOKEN не задано. Заповніть .env")
    if not admin_chat_id_raw:
        raise ValueError("ADMIN_CHAT_ID не задано. Заповніть .env")

    try:
        admin_chat_id = int(admin_chat_id_raw)
    except ValueError as exc:
        raise ValueError("ADMIN_CHAT_ID має бути числом") from exc

    return Config(bot_token=bot_token, admin_chat_id=admin_chat_id)


def init_db() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS applications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                tg_user_id INTEGER NOT NULL,
                tg_username TEXT,
                name TEXT NOT NULL,
                phone TEXT NOT NULL,
                consult_format TEXT NOT NULL,
                issue_text TEXT NOT NULL,
                contact_method TEXT NOT NULL
            )
            """
        )
        conn.commit()


def save_application(
    tg_user_id: int,
    tg_username: str,
    full_name: str,
    phone: str,
    consultation_format: str,
    question: str,
    contact_method: str,
) -> int:
    created_at = datetime.now().isoformat(timespec="seconds")
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute(
            """
            INSERT INTO applications (
                created_at, tg_user_id, tg_username, name, phone,
                consult_format, issue_text, contact_method
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                created_at,
                tg_user_id,
                tg_username,
                full_name,
                phone,
                consultation_format,
                question,
                contact_method,
            ),
        )
        conn.commit()
        return int(cur.lastrowid)


async def add_application(
    user_id: int,
    username: str,
    full_name: str,
    phone: str,
    consultation_format: str,
    question: str,
    contact_method: str,
) -> int:
    return save_application(
        tg_user_id=user_id,
        tg_username=username,
        full_name=full_name,
        phone=phone,
        consultation_format=consultation_format,
        question=question,
        contact_method=contact_method,
    )


def is_valid_phone(phone: str) -> bool:
    if not PHONE_RE.fullmatch(phone):
        return False

    digits = re.sub(r"\D", "", phone)
    return 7 <= len(digits) <= 15


def main_menu_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        [
            [KeyboardButton(BTN_BOOK)],
            [KeyboardButton(BTN_CONTACTS)],
        ],
        resize_keyboard=True,
    )


def step_keyboard(*rows: tuple[str, ...]) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        [[KeyboardButton(button) for button in row] for row in rows],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def name_keyboard() -> ReplyKeyboardMarkup:
    return step_keyboard((BTN_MENU,))


def phone_keyboard() -> ReplyKeyboardMarkup:
    return step_keyboard((BTN_BACK,), (BTN_MENU,))


def format_keyboard() -> ReplyKeyboardMarkup:
    return step_keyboard(
        (CONSULT_ORAL,),
        (CONSULT_WRITTEN,),
        (CONSULT_VIDEO,),
        (BTN_BACK,),
        (BTN_MENU,),
    )


def issue_keyboard() -> ReplyKeyboardMarkup:
    return step_keyboard((BTN_BACK,), (BTN_MENU,))


def contact_method_keyboard() -> ReplyKeyboardMarkup:
    return step_keyboard(
        (CONTACT_VIBER, CONTACT_WA, CONTACT_TG),
        (BTN_BACK,),
        (BTN_MENU,),
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = (
        "Вітаю. Це бот юриста.\n"
        "Тут можна записатися на консультацію та отримати контакти."
    )
    await update.message.reply_text(text, reply_markup=main_menu_keyboard())


async def show_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    context.user_data.clear()
    await update.message.reply_text("Головне меню:", reply_markup=main_menu_keyboard())


async def show_contacts(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "Контакти:\n"
        "Instagram: https://instagram.com/your_page\n"
        "Telegram: https://t.me/your_page\n"
        "TikTok: https://www.tiktok.com/@your_page\n"
        "Телефон: +380954354915",
        reply_markup=main_menu_keyboard(),
    )


async def book_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.clear()
    await update.message.reply_text("Як вас звати?", reply_markup=name_keyboard())
    return NAME


async def book_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data["full_name"] = update.message.text.strip()
    await update.message.reply_text(
        "Ваш номер телефону?\nПриклад: +380 000 000 000",
        reply_markup=phone_keyboard(),
    )
    return PHONE


async def book_phone(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    phone = update.message.text.strip()
    if not is_valid_phone(phone):
        await update.message.reply_text(
            "Введіть телефон у форматі: +380 000 000 000",
            reply_markup=phone_keyboard(),
        )
        return PHONE

    context.user_data["phone"] = phone
    await update.message.reply_text("Оберіть формат консультації", reply_markup=format_keyboard())
    return FORMAT


async def book_format(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    value = update.message.text.strip()
    if value not in {CONSULT_ORAL, CONSULT_WRITTEN, CONSULT_VIDEO}:
        await update.message.reply_text(
            "Будь ласка, оберіть формат кнопкою.",
            reply_markup=format_keyboard(),
        )
        return FORMAT

    context.user_data["consultation_format"] = value
    await update.message.reply_text("Коротко опишіть ваше питання", reply_markup=issue_keyboard())
    return ISSUE


async def book_issue(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data["question"] = update.message.text.strip()
    await update.message.reply_text(
        "Як з вами зручніше зв'язатися?",
        reply_markup=contact_method_keyboard(),
    )
    return CONTACT


def make_application_text(app_id: int, data: dict, user_id: int, username: str) -> str:
    return (
        f"📌 Нова заявка #{app_id}\n\n"
        f"👤 Ім'я: {data['full_name']}\n"
        f"📞 Телефон: {data['phone']}\n"
        f"🔗 Telegram: {username}\n"
        f"🆔 ID: {user_id}\n\n"
        f"💼 Формат: {data['consultation_format']}\n"
        f"📲 Спосіб зв'язку: {data['contact_method']}\n\n"
        f"❓ Питання:\n{data['question']}"
    )


async def book_contact(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    method = update.message.text.strip()
    if method not in {CONTACT_VIBER, CONTACT_WA, CONTACT_TG}:
        await update.message.reply_text(
            "Будь ласка, оберіть спосіб зв'язку кнопкою.",
            reply_markup=contact_method_keyboard(),
        )
        return CONTACT

    context.user_data["contact_method"] = method

    tg_user = update.effective_user
    username = f"@{tg_user.username}" if tg_user.username else "не вказано"
    app_id = await add_application(
        user_id=tg_user.id,
        username=tg_user.username or "",
        full_name=context.user_data["full_name"],
        phone=context.user_data["phone"],
        consultation_format=context.user_data["consultation_format"],
        question=context.user_data["question"],
        contact_method=context.user_data["contact_method"],
    )
    admin_text = make_application_text(app_id, context.user_data, tg_user.id, username)

    await update.message.reply_text(
        f"Дякуємо, заявку #{app_id} прийнято. З вами зв'яжуться.",
        reply_markup=main_menu_keyboard(),
    )

    admin_chat_id = context.application.bot_data["admin_chat_id"]
    try:
        await context.bot.send_message(chat_id=admin_chat_id, text=admin_text)
    except Exception as exc:
        logger.exception("Не вдалося надіслати повідомлення адміну: %s", exc)

    context.user_data.clear()
    return ConversationHandler.END


async def cancel_booking(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.clear()
    await update.message.reply_text("Головне меню:", reply_markup=main_menu_keyboard())
    return ConversationHandler.END


async def back_from_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    return await cancel_booking(update, context)


async def back_from_phone(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.message.reply_text("Як вас звати?", reply_markup=name_keyboard())
    return NAME


async def back_from_format(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.message.reply_text(
        "Ваш номер телефону?\nПриклад: +380 000 000 000",
        reply_markup=phone_keyboard(),
    )
    return PHONE


async def back_from_issue(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.message.reply_text("Оберіть формат консультації", reply_markup=format_keyboard())
    return FORMAT


async def back_from_contact(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.message.reply_text("Коротко опишіть ваше питання", reply_markup=issue_keyboard())
    return ISSUE


async def unknown_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "Оберіть дію з меню нижче.",
        reply_markup=main_menu_keyboard(),
    )


def build_application(config: Config) -> Application:
    app = Application.builder().token(config.bot_token).build()
    app.bot_data["admin_chat_id"] = config.admin_chat_id

    booking_handler = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex(f"^{BTN_BOOK}$"), book_start)],
        states={
            NAME: [
                MessageHandler(filters.Regex(f"^{BTN_BACK}$"), back_from_name),
                MessageHandler(filters.Regex(f"^{BTN_MENU}$"), cancel_booking),
                MessageHandler(filters.TEXT & ~filters.COMMAND, book_name),
            ],
            PHONE: [
                MessageHandler(filters.Regex(f"^{BTN_BACK}$"), back_from_phone),
                MessageHandler(filters.Regex(f"^{BTN_MENU}$"), cancel_booking),
                MessageHandler(filters.TEXT & ~filters.COMMAND, book_phone),
            ],
            FORMAT: [
                MessageHandler(filters.Regex(f"^{BTN_BACK}$"), back_from_format),
                MessageHandler(filters.Regex(f"^{BTN_MENU}$"), cancel_booking),
                MessageHandler(filters.TEXT & ~filters.COMMAND, book_format),
            ],
            ISSUE: [
                MessageHandler(filters.Regex(f"^{BTN_BACK}$"), back_from_issue),
                MessageHandler(filters.Regex(f"^{BTN_MENU}$"), cancel_booking),
                MessageHandler(filters.TEXT & ~filters.COMMAND, book_issue),
            ],
            CONTACT: [
                MessageHandler(filters.Regex(f"^{BTN_BACK}$"), back_from_contact),
                MessageHandler(filters.Regex(f"^{BTN_MENU}$"), cancel_booking),
                MessageHandler(filters.TEXT & ~filters.COMMAND, book_contact),
            ],
        },
        fallbacks=[
            CommandHandler("cancel", cancel_booking),
            MessageHandler(filters.Regex(f"^{BTN_MENU}$"), cancel_booking),
        ],
        name="booking",
        persistent=False,
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.Regex(f"^{BTN_MENU}$"), show_menu))
    app.add_handler(booking_handler)
    app.add_handler(MessageHandler(filters.Regex(f"^{BTN_CONTACTS}$"), show_contacts))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, unknown_message))

    return app


def main() -> None:
    config = load_config()
    init_db()
    app = build_application(config)
    app.run_polling()


if __name__ == "__main__":
    main()
