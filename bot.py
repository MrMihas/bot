import io
import os
import requests
from datetime import datetime
from telegram import Update
from telegram.ext import ApplicationBuilder, MessageHandler, filters, ContextTypes

BOT_TOKEN = os.getenv("BOT_TOKEN")
API_URL = "http://127.0.0.1:8000"  # FastAPI має бути запущений

# 🔹 Обробка тексту (ручне додавання)
async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    try:
        response = requests.post(
            f"{API_URL}/add-manual",
            json={"text": text}
        )
        data = response.json()
        if data.get("status") == "success":
            receipt = data.get("data", {})

            # Підставляємо сьогоднішню дату, якщо її немає
            date = receipt.get("date")
            if not date or date == "manual":
                date = datetime.now().strftime("%Y-%m-%d")

            total = round(receipt.get("total_amount", 0), 2)
            num_items = len(receipt.get("items", []))

            await update.message.reply_text(
                f"✅ Додано в Excel.\nДата: {date}\nКількість товарів: {num_items}\nЗагальна сума цього чеку: {total} грн"
            )
        else:
            await update.message.reply_text(f"❌ Помилка: {data.get('message', '')}")
    except Exception as e:
        await update.message.reply_text(f"❌ Error: {str(e)}")


# 🔹 Обробка фото
async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        # Беремо останнє фото (найбільше за розміром)
        photo = update.message.photo[-1]
        file_obj = await photo.get_file()

        # Завантажуємо в пам'ять (BytesIO)
        bio = io.BytesIO()
        await file_obj.download_to_memory(out=bio)
        bio.seek(0)

        # Відправляємо на FastAPI
        files = {"file": ("receipt.jpg", bio, "image/jpeg")}
        response = requests.post(f"{API_URL}/analyze-receipt", files=files)
        data = response.json()

        if data.get("status") == "success":
            receipt = data.get("data", {})
            total = round(receipt.get("total_amount", 0), 2)
            await update.message.reply_text(
                f"✅ Чек оброблено і записано.\n{data.get('summary', '')}\nЗагальна сума цього чеку: {total} грн"
            )
        else:
            await update.message.reply_text(f"❌ Помилка: {data.get('message', '')}")

    except Exception as e:
        await update.message.reply_text(f"❌ Error: {str(e)}")


def main():
    app = ApplicationBuilder().token(BOT_TOKEN).build()

    # Додаємо обробники
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    app.add_handler(MessageHandler(filters.PHOTO, handle_photo))

    print("Bot started...")
    app.run_polling()


if __name__ == "__main__":
    main()