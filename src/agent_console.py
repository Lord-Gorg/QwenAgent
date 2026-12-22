import ctypes.wintypes
import ctypes
import os
import subprocess
import base64
import re
import time
from io import BytesIO
import pyautogui
from openai import OpenAI
from crewai import Agent, Task, Crew, LLM
from crewai.tools import tool
import ctypes
import os
import subprocess
# Отключаем масштабирование Windows (DPI) СТРОГО ДО импорта pyautogui
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

import base64
import time
from io import BytesIO
from PIL import ImageDraw
import pyautogui
import pyperclip
import uiautomation as auto
from openai import OpenAI
from crewai import Agent, Task, Crew, LLM
from crewai.tools import tool

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TASK_FILE = os.path.join(BASE_DIR, "task.txt")
LOGS_DIR = os.path.join(BASE_DIR, "logs")

pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.4

REQUIRE_APPROVAL = True
vision_client = OpenAI(base_url="http://localhost:11434/v1", api_key="ollama")
summary_log = []
ui_elements_map = {}

def minimize_vscode():
    print("📉 Сворачиваю окно VS Code через 2 секунды...")
    time.sleep(2.0)
    hwnd = ctypes.windll.user32.GetForegroundWindow()
    if hwnd:
        ctypes.windll.user32.ShowWindow(hwnd, 6)
    time.sleep(1.0)

def restore_vscode():
    pyautogui.hotkey("alt", "tab")
    time.sleep(0.5)

def read_task_from_file():
    if not os.path.exists(TASK_FILE):
        with open(TASK_FILE, "w", encoding="utf-8") as f:
            f.write("Открой калькулятор и мышкой нажми кнопки 2, +, 2, = так, чтобы на экране появилось 4.")
    with open(TASK_FILE, "r", encoding="utf-8") as f:
        return f.read().strip()

def check_approval(action_desc: str) -> tuple[bool, str]:
    """Единая проверка безопасности перед любым действием на ПК"""
    if not REQUIRE_APPROVAL:
        summary_log.append(f"- {action_desc}")
        return True, "OK"

    restore_vscode()
    print(f"\n⚠️ ЗАПРОС РАЗРЕШЕНИЯ: {action_desc}")
    ans = input("Разрешить? (y - да / n - нет / или текст подсказки): ").strip()
    minimize_vscode()

    if ans.lower() == "y":
        summary_log.append(f"- {action_desc}")
        return True, "OK"
    return False, f"ОТКЛОНЕНО ПОЛЬЗОВАТЕЛЕМ: {ans}"

def capture_som_screen():
    """Сканирует активное окно, нумерует кнопки, файлы и папки, [2]..."""
    global ui_elements_map
    ui_elements_map = {}

    screenshot = pyautogui.screenshot().convert("RGB")
    draw = ImageDraw.Draw(screenshot)

    window = auto.GetForegroundControl()
    idx = 1

    for control, _ in auto.WalkControl(window, maxDepth=10):
        try:
            rect = control.BoundingRectangle
            w = rect.right - rect.left
            h = rect.bottom - rect.top
            if w > 10 and h > 10 and control.ControlTypeName in [
                "ButtonControl",
                "EditControl",
                "DocumentControl",
                "MenuItemControl",
                "ListItemControl",
                "DataItemControl",
                "TabItemControl",
                "TreeItemControl",  # <-- Левая панель навигации и диски в Проводнике!
            ]:
                cx = int((rect.left + rect.right) / 2)
                cy = int((rect.top + rect.bottom) / 2)
                # Сохраняем 4 значения: X, Y, имя и тип элемента (для авто-двойного клика)
                ui_elements_map[idx] = (cx, cy, control.Name, control.ControlTypeName)

                draw.rectangle([(rect.left, rect.top), (rect.right, rect.bottom)], outline="red", width=2)
                draw.rectangle([(rect.left, rect.top), (rect.left + 32, rect.top + 18)], fill="yellow")
                draw.text((rect.left + 4, rect.top + 2), f"[{idx}]", fill="black")
                idx += 1
        except Exception:
            continue

    os.makedirs(LOGS_DIR, exist_ok=True)
    screenshot.save(os.path.join(LOGS_DIR, "last_som_view.png"))

    screenshot.thumbnail((1024, 1024))
    buffered = BytesIO()
    screenshot.save(buffered, format="PNG")
    return base64.b64encode(buffered.getvalue()).decode("utf-8")

def manage_summary_file():
    os.makedirs(LOGS_DIR, exist_ok=True)
    filename = os.path.join(LOGS_DIR, f"summary_{time.strftime('%Y%m%d_%H%M%S')}.txt")
    print("\n" + "=" * 45)
    print("📊 ИТОГОВЫЙ ОТЧЕТ О РАБОТЕ АГЕНТА")
    print("=" * 45)
    for line in summary_log:
        print(line)
    print("=" * 45)
    choice = input("\n1 - Сохранить отчет в logs/\n2 - Удалить\n> ").strip()
    if choice == "1":
        with open(filename, "w", encoding="utf-8") as f:
            f.write("\n".join(summary_log))
        print(f"💾 Сохранено в: {filename}")

# =====================================================================
# ПОЛНЫЙ СПЕКТР ОТДЕЛЬНЫХ ИНСТРУМЕНТОВ АГЕНТА (С ЧЕТКИМ ОПИСАНИЕМ)
# =====================================================================

@tool("look_at_screen")
def look_at_screen(question: str) -> str:
    """
    Делает скриншот экрана и пронумеровывает все кнопки активного окна желтыми метками, [2], [3]...
    Возвращает описание происходящего на экране и текстовый список всех доступных кнопок с их номерами ID.
    Используй этот инструмент, чтобы увидеть экран, прочитать результат или узнать ID кнопки для клика.
    """
    print(f"\n👀 [Зрение]: Анализирую экран ('{question}')...")
    img_b64 = capture_som_screen()
    elements_list = "\n".join([f"[{k}] - '{v[2]}'" for k, v in ui_elements_map.items() if v[2]])

    sys_prompt = (
        "Ты — система зрения Windows. На скриншоте кнопки помечены рамками и номерами, [2]... "
        "Опиши текущее состояние экрана, прочитай текст/цифры на дисплее программ и укажи точный номер [ID] нужной кнопки."
    )
    try:
        response = vision_client.chat.completions.create(
            model="qwen2.5vl:7b",
            messages=[
                {"role": "system", "content": sys_prompt},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": f"{question}\n\nНайденные кнопки окна:\n{elements_list}"},
                        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{img_b64}"}},
                    ],
                },
            ],
            temperature=0.05,
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        return f"Ошибка зрения: {e}"
from rapidocr_onnxruntime import RapidOCR
ocr_engine = RapidOCR()

@tool("click_text")
def click_text(target_text: str) -> str:
    """
    Находит указанный текст или надпись на экране с помощью оптического распознавания (OCR) 
    и кликает левой кнопкой мыши прямо по центру этой надписи. 
    Используй, если нужной кнопки нет в списке [ID] (например, в браузере, Telegram или играх).
    Пример: click_text('YouTube') или click_text('Отправить')
    """
    screenshot = pyautogui.screenshot()
    result, _ = ocr_engine(screenshot)
    if not result:
        return f"Текст '{target_text}' не найден на экране."

    for box, text, confidence in result:
        if target_text.lower() in text.lower() and confidence > 0.5:
            # Вычисляем геометрический центр найденного слова
            cx = int(sum(pt[0] for pt in box) / 4)
            cy = int(sum(pt[1] for pt in box) / 4)
            ok, msg = check_approval(f"OCR-клик по тексту '{text}' в ({cx}, {cy})")
            if not ok:
                return msg
            pyautogui.moveTo(cx, cy, duration=0.4)
            pyautogui.doubleClick()
            return f"Успешно выполнен клик по тексту '{text}' в координатах ({cx}, {cy})."

    return f"Надпись '{target_text}' не обнаружена на экране. Попробуй другое слово или вызови ask_user_for_help."
@tool("open_new_window")
def open_new_window(app_name: str) -> str:
    """
    Принудительно открывает НОВОЕ отдельное окно программы (даже если программа уже запущена).
    Используй ТОЛЬКО когда пользователь явно просит открыть 'новое окно' или 'еще одно окно'.
    Примеры app_name: 'chrome', 'calc', 'notepad', 'explorer'.
    """
    ok, msg = check_approval(f"Открытие НОВОГО окна программы: {app_name}")
    if not ok:
        return msg

    clean_name = app_name.lower().replace(".exe", "")
    try:
        if "chrome" in clean_name:
            # Специальный флаг для принудительного открытия нового окна Chrome
            subprocess.Popen(["cmd", "/c", "start", "chrome", "--new-window"], shell=True)
        elif "edge" in clean_name or "msedge" in clean_name:
            subprocess.Popen(["cmd", "/c", "start", "msedge", "--new-window"], shell=True)
        else:
            os.startfile(f"{clean_name}.exe")
        time.sleep(2.0)
        return f"Новое окно '{clean_name}' успешно открыто и выведено на передний план."
    except Exception as e:
        return f"Ошибка при открытии нового окна '{app_name}': {e}"

@tool("open_app")
def open_app(app_name: str, force_new: bool = False) -> str:
    """
    Открывает программу Windows.
    Если force_new=False (по умолчанию) — сначала ищет уже открытое окно и переключается на него.
    Если force_new=True (когда пользователь просит открыть НОВОЕ окно или еще одну копию) — всегда запускает новый экземпляр программы.
    Примеры app_name: 'calc', 'notepad', 'chrome', 'explorer'.
    """
    window_titles = {
        "calc": ["Калькулятор", "Calculator"],
        "notepad": ["Блокнот", "Notepad"],
        "chrome": ["Google Chrome", "Chrome"],
        "mspaint": ["Paint"],
        "explorer": ["Проводник", "File Explorer"],
    }

    clean_name = app_name.lower().replace(".exe", "")
    search_titles = window_titles.get(clean_name, [clean_name])

    # 1. Ищем существующее окно, ТОЛЬКО если не запрошено новое (force_new=False)
    if not force_new:
        found_hwnd = None
        found_title = ""

        def enum_windows_callback(hwnd, _):
            nonlocal found_hwnd, found_title
            if ctypes.windll.user32.IsWindowVisible(hwnd):
                length = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
                if length > 0:
                    buff = ctypes.create_unicode_buffer(length + 1)
                    ctypes.windll.user32.GetWindowTextW(hwnd, buff, length + 1)
                    title = buff.value
                    if any(t.lower() in title.lower() for t in search_titles):
                        found_hwnd = hwnd
                        found_title = title
                        return False
            return True

        WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        ctypes.windll.user32.EnumWindows(WNDENUMPROC(enum_windows_callback), 0)

        if found_hwnd:
            ok, msg = check_approval(f"Переключение на уже открытое окно: '{found_title}'")
            if not ok:
                return msg
            ctypes.windll.user32.ShowWindow(found_hwnd, 9)  # SW_RESTORE
            ctypes.windll.user32.SetForegroundWindow(found_hwnd)
            time.sleep(1.0)
            return f"Программа '{found_title}' уже была открыта! Окно выведено на передний план."

    # 2. Запускаем новое окно (если не найдено старое ИЛИ передан флаг force_new=True)
    ok, msg = check_approval(f"Запуск нового окна программы: {app_name}")
    if not ok:
        return msg
    try:
        target = app_name if app_name.endswith(".exe") else f"{app_name}.exe"
        os.startfile(target)
        time.sleep(2.0)
        return f"Новое окно '{target}' успешно запущено."
    except Exception as e:
        return f"Не удалось запустить '{app_name}': {e}"

@tool("click_element")
def click_element(element_id: int) -> str:
    """
    Нажимает на элемент интерфейса по его номеру element_id (из списка look_at_screen).
    Для папок и файлов автоматически делает двойной клик, для кнопок — одинарный.
    Пример: click_element(14)
    """
    if isinstance(element_id, dict):
        element_id = int(element_id.get("element_id", 0))
    element_id = int(element_id)

    if element_id not in ui_elements_map:
        return f"Элемент с ID {element_id} не найден. Сначала вызови look_at_screen."

    # Поддержка старого (3 элемента) и нового (4 элемента) формата кортежа
    item = ui_elements_map[element_id]
    cx, cy, name = item[0], item[1], item[2]
    ctrl_type = item[3] if len(item) > 3 else ""

    is_double = ctrl_type in ["ListItemControl", "DataItemControl"]
    action_name = "Двойной клик" if is_double else "Клик"

    ok, msg = check_approval(f"{action_name} по элементу [{element_id}] ('{name}')")
    if not ok:
        return msg

    pyautogui.moveTo(cx, cy, duration=0.4)
    if is_double:
        pyautogui.doubleClick()
    else:
        pyautogui.click()
    return f"Выполнен {action_name.lower()} по элементу [{element_id}] ('{name}')."

@tool("double_click_coords")
def double_click_coords(x: int, y: int) -> str:
    """
    Выполняет двойной клик левой кнопкой мыши по указанным экранным координатам X и Y (для открытия иконок и папок).
    """
    ok, msg = check_approval(f"Двойной клик в ({x}, {y})")
    if not ok:
        return msg
    pyautogui.moveTo(x, y, duration=0.4)
    pyautogui.doubleClick()
    return f"Выполнен двойной клик в ({x}, {y})."
@tool("double_click_element")
def double_click_element(element_id: int) -> str:
    """
    Выполняет двойной клик левой кнопкой мыши по центру элемента с указанным номером element_id (из списка look_at_screen).
    Используй для открытия папок, файлов и ярлыков на рабочем столе или в Проводнике.
    Пример: double_click_element(8)
    """
    if element_id not in ui_elements_map:
        return f"Элемент с ID {element_id} не найден в текущем списке. Сначала вызови look_at_screen."
    cx, cy, name = ui_elements_map[element_id]
    ok, msg = check_approval(f"Двойной клик по элементу [{element_id}] ('{name}')")
    if not ok:
        return msg
    pyautogui.moveTo(cx, cy, duration=0.4)
    pyautogui.doubleClick()
    return f"Выполнен двойной клик по элементу [{element_id}] ('{name}')."

@tool("close_window")
def close_window(app_name: str = "") -> str:
    """
    Закрывает окно программы.
    Если указан app_name (например, 'calc', 'notepad', 'chrome') — находит окно этой программы и закрывает его.
    Если app_name не указан (пустая строка) — закрывает текущее активное окно (через Alt+F4).
    """
    if not app_name.strip():
        ok, msg = check_approval("Закрытие текущего активного окна (Alt+F4)")
        if not ok:
            return msg
        pyautogui.hotkey("alt", "f4")
        time.sleep(0.5)
        return "Текущее активное окно закрыто."

    window_titles = {
        "calc": ["Калькулятор", "Calculator"],
        "notepad": ["Блокнот", "Notepad"],
        "chrome": ["Google Chrome", "Chrome"],
        "winword": ["Word"],
        "word": ["Word"],
        "mspaint": ["Paint"],
        "explorer": ["Проводник", "File Explorer"],
    }
    clean_name = app_name.lower().replace(".exe", "").strip()
    search_titles = window_titles.get(clean_name, [clean_name])
    found_hwnd = None
    found_title = ""

    def enum_windows_callback(hwnd, _):
        nonlocal found_hwnd, found_title
        if ctypes.windll.user32.IsWindowVisible(hwnd):
            length = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
            if length > 0:
                buff = ctypes.create_unicode_buffer(length + 1)
                ctypes.windll.user32.GetWindowTextW(hwnd, buff, length + 1)
                title = buff.value
                if any(t.lower() in title.lower() for t in search_titles):
                    found_hwnd = hwnd
                    found_title = title
                    return False
        return True

    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    ctypes.windll.user32.EnumWindows(WNDENUMPROC(enum_windows_callback), 0)

    if found_hwnd:
        ok, msg = check_approval(f"Закрытие окна программы: '{found_title}'")
        if not ok:
            return msg
        # WM_CLOSE = 0x0010 — корректно закрывает окно программы
        ctypes.windll.user32.PostMessageW(found_hwnd, 0x0010, 0, 0)
        time.sleep(0.5)
        return f"Окно '{found_title}' успешно закрыто."

    return f"Открытое окно для '{app_name}' не найдено."

@tool("type_text")
def type_text(text: str) -> str:
    """
    Вводит любой текст (на русском или английском языке), цифры или символы с клавиатуры в активное окно.
    Пример: type_text('Привет мир') или type_text('2+2=')
    """
    ok, msg = check_approval(f"Ввод текста: '{text}'")
    if not ok:
        return msg

    # Кликаем в центр активного окна, чтобы гарантированно поставить курсор внутрь Блокнота/Word
    try:
        hwnd = ctypes.windll.user32.GetForegroundWindow()
        rect = ctypes.wintypes.RECT()
        ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect))
        cx = int((rect.left + rect.right) / 2)
        cy = int((rect.top + rect.bottom) / 2)
        pyautogui.click(cx, cy)
        time.sleep(0.2)
    except Exception:
        pass

    if text.isascii():
        pyautogui.write(text, interval=0.05)
    else:
        pyperclip.copy(text)
        time.sleep(0.2)
        # Shift+Insert работает на 100% независимо от русской или английской раскладки!
        pyautogui.hotkey("shift", "insert")
    time.sleep(0.3)
    return f"Текст '{text}' успешно введен."

@tool("press_key")
def press_key(key_name: str) -> str:
    """
    Нажимает одиночную системную клавишу на клавиатуре.
    Примеры аргумента key_name: 'enter', 'win', 'esc', 'tab', 'backspace', 'space'.
    """
    ok, msg = check_approval(f"Нажатие клавиши: '{key_name}'")
    if not ok:
        return msg
    pyautogui.press(key_name)
    return f"Клавиша '{key_name}' нажата."

@tool("scroll_screen")
def scroll_screen(direction: str) -> str:
    """
    Прокручивает колесико мыши вверх или вниз в текущем окне.
    Допустимые значения direction: 'down' (вниз) или 'up' (вверх).
    """
    ok, msg = check_approval(f"Прокрутка экрана: {direction}")
    if not ok:
        return msg
    pyautogui.scroll(-400 if direction.lower() == "down" else 400)
    return f"Выполнена прокрутка: {direction}."

@tool("ask_user_for_help")
def ask_user_for_help(problem_description: str = "Возникла сложность при выполнении шага.") -> str:
    """
    Останавливает работу и задает вопрос пользователю, если ты зашла в тупик.
    Передай краткое описание проблемы строкой.
    """
    # Защита, если 7B-модель передала словарь вместо строки
    if isinstance(problem_description, dict):
        problem_description = str(problem_description.get("problem_description", problem_description))

    restore_vscode()
    print("\n" + "?" * 45)
    print("🤔 АГЕНТ В СТУПОРЕ И ПРОСИТ ПОМОЩИ:")
    print(f"💬 {problem_description}")
    print("?" * 45)

    user_reply = input("Введи подсказку для продолжения (или 'stop' для выхода): ").strip()
    if user_reply.lower() == "stop":
        raise KeyboardInterrupt("Остановлено пользователем.")

    summary_log.append(f"- [Помощь]: {problem_description} -> {user_reply}")
    minimize_vscode()
    return f"Ответ пользователя: {user_reply}. Продолжай выполнение задачи с учетом этой подсказки."

# =====================================================================
# ЗАПУСК АГЕНТА
# =====================================================================

def main():
    global summary_log, REQUIRE_APPROVAL
    task_text = read_task_from_file()
    mode = input("\nВключить подтверждение перед КАЖДЫМ действием? (y/n) [y]: ").strip().lower()
    REQUIRE_APPROVAL = mode != "n"

    summary_log = [f"Задача: {task_text}"]
    minimize_vscode()

    qwen_llm = LLM(
        model="openai/qwen2.5vl:7b",
        base_url="http://localhost:11434/v1",
        api_key="ollama",
        extra_body={"options": {"num_ctx": 4096}},
    )


    all_tools = [
        look_at_screen,
        open_app,
        click_element,
        #double_click_coords,
        type_text,
        press_key,
        scroll_screen,
        ask_user_for_help,
        open_new_window,
        click_text,
        #double_click_element,
        close_window  

    ]

    windows_operator = Agent(
        role="Автономный оператор Windows",
        goal=f"Выполнить задачу пользователя: {task_text}",
         backstory=(
            "Ты — автономный, высокоточный оператор Windows. Твоя цель — выполнять задачи пользователя на ПК до полного завершения.\n\n"
            "=== ТВОЙ ПОЛНЫЙ АРСЕНАЛ ИНСТРУМЕНТОВ ===\n"
            "1. `look_at_screen(question)` — Сделать скриншот, получить номера элементов [ID] и проверить состояние экрана.\n"
            "2. `open_app(app_name)` — Открыть программу ('calc', 'notepad', 'chrome', 'explorer') или переключиться на её окно.\n"
            "3. `open_new_window(app_name)` — Принудительно открыть НОВОЕ отдельное окно программы.\n"
            "4. `close_window(app_name)` — Закрыть окно программы (например, 'calc') или активное окно (если передать '').\n"
            "5. `open_url(url_or_query)` — Открыть сайт по ссылке или выполнить поиск в браузере.\n"
            "6. `click_element(element_id)` — Нажать на элемент по его номеру [ID] со скриншота (папки и файлы открываются автоматически).\n"
            "7. `click_text(target_text)` — Найти надпись на экране через OCR и кликнуть в её центр (для браузера и нестандартных окон без [ID]).\n"
            "8. `double_click_coords(x, y)` — Двойной клик по точным пиксельным координатам.\n"
            "9. `type_text(text)` — Напечатать любой текст с клавиатуры в активное окно.\n"
            "10. `press_key(key_name)` — Нажать клавишу ('enter', 'win', 'esc', 'tab', 'space').\n"
            "11. `press_hotkey(keys)` — Нажать сочетание клавиш (например: 'ctrl+shift+a', 'ctrl+l', 'alt+tab').\n"
            "12. `scroll_screen(direction)` — Прокрутить колесико мыши ('down' или 'up').\n"
            "13. `ask_user_for_help(problem_description)` — Задать вопрос человеку, если возник тупик.\n\n"
            "=== ЖЕСТКИЕ ПРАВИЛА ПОВЕДЕНИЯ ===\n"
            "- ПРИОРИТЕТ ПРИЦЕЛА: Чтобы нажать на кнопку, папку или файл — сначала вызови `look_at_screen`, найди его номер [ID] и вызови `click_element(ID)`. Если у элемента нет [ID] — используй `click_text('название')`.\n"
            "- БРАУЗЕР И КЛАВИАТУРА: Для сайтов используй `open_url`. Для поиска вкладки в Chrome жми `press_hotkey('ctrl+shift+a')`. Для ввода текста всегда используй `type_text`.\n"
            "- ОБЯЗАТЕЛЬНАЯ ПРОВЕРКА: После КАЖДОГО действия вызывай `look_at_screen`, чтобы убедиться в результате.\n"
            "- ЗАПРЕТ НА РАННИЙ ВЫХОД: Не завершай задачу, пока `look_at_screen` не подтвердит, что цель достигнута.\n"
            "- ВЫХОД ИЗ СТУПОРА: Если действие не сработало 2 раза подряд — немедленно вызови `ask_user_for_help`."
        ),

        tools=all_tools,
        llm=qwen_llm,
        verbose=True,
        max_iter=20,
    )

    main_task = Task(
        description=f"Выполни задачу пользователя: '{task_text}'. Используй доступные инструменты и проверяй экран.",
        expected_output="Подтверждение того, что задача полностью выполнена и проверена на экране.",
        agent=windows_operator,
    )

    crew = Crew(agents=[windows_operator], tasks=[main_task], verbose=True)
    print("\n🚀 Запуск агента с полным набором инструментов...")
    try:
        result = crew.kickoff()
        restore_vscode()
        print(f"\n✅ Финальный ответ:\n{result}")
    except KeyboardInterrupt:
        print("\n🛑 Остановлено.")

    manage_summary_file()

if __name__ == "__main__":
    main()
