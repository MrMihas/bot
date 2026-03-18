import os
import io
import json
from datetime import datetime
from fastapi import FastAPI, UploadFile, File, HTTPException, Body
from PIL import Image
from google import genai
from dotenv import load_dotenv
from openpyxl import Workbook, load_workbook

load_dotenv()
API_KEY = os.getenv("GEMINI_API_KEY")
client = genai.Client(api_key=API_KEY)

app = FastAPI(title="Receipt Analyzer API")
EXCEL_FILE = "receipts.xlsx"

def save_to_excel(data):
    """Записує дані у Excel та повертає загальну суму всіх чеків"""
    wb = None
    try:
        if os.path.exists(EXCEL_FILE):
            wb = load_workbook(EXCEL_FILE)
            ws = wb.active
        else:
            wb = Workbook()
            ws = wb.active
            ws.append(["Дата покупки", "Назва продукту", "Ціна"])  # заголовки

        date = data.get("date") or datetime.now().strftime("%Y-%m-%d")
        total = round(float(data.get("total_amount", 0)), 2)

        # додаємо товари
        for item in data.get("items", []):
            price = round(float(item.get("price", 0)), 2)
            ws.append([date, item.get("name"), price])

        # рядок з сумою чеку
        ws.append(["", "ЗАГАЛОМ:", total])
        ws.append([])

        wb.save(EXCEL_FILE)

        # обчислюємо загальну суму всіх чеків у колонці C
        total_sum = 0
        for row in ws.iter_rows(min_row=2, values_only=True):
            if row[1] == "ЗАГАЛОМ:":
                try:
                    total_sum += float(row[2])
                except:
                    pass

        total_sum = round(total_sum, 2)
        return total_sum

    finally:
        if wb:
            wb.close()


@app.post("/analyze-receipt")
async def analyze_receipt(file: UploadFile = File(...)):
    if not file.content_type.startswith("image/"):
        return {"status": "error", "message": "Будь ласка, завантажте файл зображення."}

    raw_text = ""
    try:
        img_content = await file.read()
        img = Image.open(io.BytesIO(img_content))

        prompt = """
        Проаналізуй фото цього чека. 
        Витягни дані у форматі JSON з такими полями:
        - store_name
        - date
        - items (масив з name та price)
        - total_amount
        Поверни ТІЛЬКИ JSON.
        """

        response = client.models.generate_content(
            model='gemini-2.5-flash',
            contents=[prompt, img]
        )

        raw_text = response.text or ""
        clean_json_str = raw_text.replace('```json', '').replace('```', '').strip()

        # захист JSON
        try:
            result_data = json.loads(clean_json_str)
        except:
            return {"status": "error", "message": "Некоректний JSON від AI", "raw": raw_text}

        # округлюємо total_amount
        result_data["total_amount"] = round(float(result_data.get("total_amount", 0)), 2)

        # запис у Excel та отримання загальної суми
        total_sum = save_to_excel(result_data)

        summary = f"Магазин: {result_data.get('store_name')} | Сума чеку: {result_data.get('total_amount')} грн | Загальна сума всіх витрат: {total_sum} грн"

        return {"status": "success", "summary": summary, "data": result_data, "total_sum": total_sum}

    except Exception as e:
        return {"status": "error", "message": str(e), "raw": raw_text}


@app.post("/add-manual")
async def add_manual(data: dict = Body(...)):
    try:
        text = data.get("text", "")
        items = []
        total = 0
        parts = text.split(",")

        for part in parts:
            words = part.strip().split()
            if len(words) < 2:
                continue
            name = " ".join(words[:-1])
            try:
                price = round(float(words[-1]), 2)
            except:
                return {"status": "error", "message": f"Не вдалося конвертувати ціну: {words[-1]}"}
            items.append({"name": name, "price": price})
            total += price

        total = round(total, 2)
        receipt = {
            "store_name": "ручне введення",
            "date": datetime.now().strftime("%Y-%m-%d"),
            "items": items,
            "total_amount": total
        }

        # запис у Excel та загальна сума всіх чеків
        total_sum = save_to_excel(receipt)

        return {"status": "success", "data": receipt, "total_sum": total_sum}

    except Exception as e:
        return {"status": "error", "message": str(e)}


@app.get("/")
def health_check():
    return {"status": "online", "model": "gemini-2.5-flash"}