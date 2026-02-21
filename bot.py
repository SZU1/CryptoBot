import logging
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
import sqlite3
import asyncio
import random
from html import escape


BOT_TOKEN = "YOUR_TOCKEN"

# Настройка логирования
logging.basicConfig(level=logging.INFO)

# Инициализация бота и диспетчера
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# --- Класс состояний для FSM ---
class QuizState(StatesGroup):
    waiting_for_answer = State()

# --- Функции для работы с БД ---
def init_db():
    """Создает таблицы в базе данных, если они не существуют."""
    conn = sqlite3.connect('quiz_bot.db')
    c = conn.cursor()
    # Таблица пользователей
    c.execute('''CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY,
                    username TEXT,
                    level TEXT DEFAULT 'novice',
                    progress TEXT DEFAULT ''
                 )''')
    # Таблица вопросов (упрощенная структура)
    c.execute('''CREATE TABLE IF NOT EXISTS questions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    topic TEXT NOT NULL,
                    difficulty TEXT NOT NULL,
                    question_text TEXT NOT NULL,
                    correct_answer TEXT NOT NULL,
                    options TEXT -- JSON строка для вариантов ответов
                 )''')
    conn.commit()
    conn.close()

def get_user_level(user_id):
    """Получает уровень пользователя из БД."""
    conn = sqlite3.connect('quiz_bot.db')
    c = conn.cursor()
    c.execute("SELECT level FROM users WHERE id=?", (user_id,))
    result = c.fetchone()
    conn.close()
    return result[0] if result else 'novice'

def update_user_level(user_id, new_level):
    """Обновляет уровень пользователя в БД."""
    conn = sqlite3.connect('quiz_bot.db')
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO users (id, username, level) VALUES (?, ?, ?)",
              (user_id, f"user_{user_id}", new_level))
    conn.commit()
    conn.close()

# --- Пример начального списка вопросов (для демонстрации) ---
# В реальном проекте вопросы будут загружаться из БД
QUESTIONS_DB = [
    {
        "topic": "networks",
        "difficulty": "novice",
        "question_text": "Что означает аббревиатура IP?",
        "options": ["Internet Protocol", "Internal Process", "Integrated Program", "Information Port"],
        "correct_answer": "Internet Protocol"
    },
    {
        "topic": "cryptography",
        "difficulty": "intermediate",
        "question_text": "Какой алгоритм является симметричным?",
        "options": ["RSA", "ECC", "AES", "DSA"],
        "correct_answer": "AES"
    },
    {
        "topic": "vulnerabilities",
        "difficulty": "advanced",
        "question_text": "Что такое SSRF?",
        "options": ["Server-Side Request Forgery", "Secure Shell Remote Forwarding", "Software Security Review Framework", "Simple Session Redirection Fault"],
        "correct_answer": "Server-Side Request Forgery"
    },
    {
        "topic": "fact_or_lie",
        "difficulty": "novice",
        "question_text": "Фишинг — это метод социальной инженерии.",
        "correct_answer": "Правда"
    },
    {
        "topic": "fact_or_lie",
        "difficulty": "intermediate",
        "question_text": "SSL/TLS используется только для шифрования веб-трафика.",
        "correct_answer": "Ложь"
    },
    {
        "topic": "fact_or_lie",
        "difficulty": "advanced",
        "question_text": "Zero-day уязвимость — это уязвимость, о которой разработчику стало известно менее 24 часов назад.",
        "correct_answer": "Ложь"
    }
]

TUTORIAL_LINKS = {
    "networks": "https://example.com/networks_basics",
    "cryptography": "https://example.com/cryptography_fundamentals",
    "vulnerabilities": "https://example.com/common_vulnerabilities",
    "tools": "https://example.com/security_tools_guide",
    "protocols": "https://example.com/security_protocols"
}
# --- Создание клавиатур ---
def main_menu_keyboard():
    keyboard_layout = [
        [KeyboardButton(text='📚 Обучающие материалы')],
        [KeyboardButton(text='❓ Вопросы')],
        [KeyboardButton(text='🎮 Мини-игры')],
        [KeyboardButton(text='📊 Прогресс')],
        [KeyboardButton(text='⚙️ Настройки')]
    ]
    keyboard = ReplyKeyboardMarkup(keyboard=keyboard_layout, resize_keyboard=True)
    return keyboard

def quiz_menu_keyboard():
    keyboard_layout = [
        [KeyboardButton(text='🧠 Начать викторину')],
        [KeyboardButton(text='🎯 Угадай уязвимость')],
        [KeyboardButton(text='✅ Правда или ложь?')],
        [KeyboardButton(text='🔙 Назад')]
    ]
    keyboard = ReplyKeyboardMarkup(keyboard=keyboard_layout, resize_keyboard=True)
    return keyboard

def tutorials_menu_keyboard():
    """Создает клавиатуру с кнопками для выбора темы обучающих материалов."""
    keyboard_layout = []
    for topic in TUTORIAL_LINKS:
        # Используем callback_data для обозначения темы
        keyboard_layout.append([InlineKeyboardButton(text=topic.replace('_', ' ').title(), callback_data=f"tutorial:{topic}")])
    keyboard_layout.append([InlineKeyboardButton(text='🔙 Назад', callback_data="back_to_main")])
    return InlineKeyboardMarkup(inline_keyboard=keyboard_layout)

def level_selection_keyboard():
    keyboard_layout = [
        [KeyboardButton(text='Новичок')],
        [KeyboardButton(text='Средний')],
        [KeyboardButton(text='Продвинутый')],
        [KeyboardButton(text='🔙 Назад')]
    ]
    keyboard = ReplyKeyboardMarkup(keyboard=keyboard_layout, resize_keyboard=True)
    return keyboard

def create_question_inline_keyboard(original_options, shuffled_options, question_index):
    """Создает инлайн-клавиатуру с вариантами ответа."""
    keyboard = []

    for shuffled_idx, option_text in enumerate(shuffled_options):
        # Найдем индекс этого варианта в оригинальном списке
        original_idx = original_options.index(option_text)
        # Передаем индекс вопроса и индекс варианта в ОРИГИНАЛЬНОМ списке
        callback_data = f"answer:{question_index}:{original_idx}"
        keyboard.append([InlineKeyboardButton(text=option_text, callback_data=callback_data)])

    return InlineKeyboardMarkup(inline_keyboard=keyboard)

# --- Обработчики команд и сообщений ---
@dp.message(Command("start"))
async def send_welcome(message: types.Message):
    user_id = message.from_user.id
    username = message.from_user.username or f"User_{user_id}"
    await bot.send_message(
        chat_id=message.chat.id,
        text=f"Привет, {username}! 👋\n\n"
             f"Я ваш помощник в подготовке к техническим собеседованиям по кибербезопасности.\n"
             f"Выберите действие:",
        reply_markup=main_menu_keyboard()
    )
    # При первом запуске добавляем пользователя в БД
    conn = sqlite3.connect('quiz_bot.db')
    c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO users (id, username) VALUES (?, ?)", (user_id, username))
    conn.commit()
    conn.close()

@dp.message(lambda message: message.text == '📚 Обучающие материалы')
async def handle_tutorials(message: types.Message):
    await bot.send_message(
        chat_id=message.chat.id,
        text="Выберите тему для обучающих материалов:",
        reply_markup=tutorials_menu_keyboard()
    )

@dp.callback_query(lambda c: c.data.startswith('tutorial:'))
async def process_callback_tutorial(callback_query: types.CallbackQuery):
    """Обрабатывает нажатие на кнопку с темой обучающего материала."""
    await bot.answer_callback_query(callback_query.id) # Отвечаем на callback

    # Разбор callback_data
    # Формат: tutorial:{topic}
    topic = callback_query.data.split(':', 1)[1]

    if topic in TUTORIAL_LINKS:
        link = TUTORIAL_LINKS[topic]
        # --- Используем HTML и экранируем название темы ---
        topic_formatted = topic.replace('_', ' ').title()
        escaped_topic = escape(topic_formatted) # Экранируем специальные символы HTML
        message_text = f'Вот ссылка на обучающие материалы по теме <b>{escaped_topic}</b>:\n\n{link}'

        await bot.send_message(
            chat_id=callback_query.message.chat.id,
            text=message_text,
            parse_mode='HTML', # Указываем HTML
            # Можно добавить inline_keyboard с кнопкой "Назад" или "Другая тема"
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text='Другая тема', callback_data='back_to_tutorials')],
                [InlineKeyboardButton(text='🔙 Назад', callback_data='back_to_main')]
            ])
        )
    else:
        await bot.send_message(chat_id=callback_query.message.chat.id, text="Материалы по этой теме пока недоступны.")

    """Обрабатывает нажатие на кнопку с темой обучающего материала."""
    await bot.answer_callback_query(callback_query.id) # Отвечаем на callback

    # Разбор callback_data
    # Формат: tutorial:{topic}
    topic = callback_query.data.split(':', 1)[1]

    if topic in TUTORIAL_LINKS:
        link = TUTORIAL_LINKS[topic]
        await bot.send_message(
            chat_id=callback_query.message.chat.id,
            text=f"Вот ссылка на обучающие материалы по теме *{topic.replace('_', ' ').title()}*:\n\n{link}",
            parse_mode='Markdown',
            # Можно добавить inline_keyboard с кнопкой "Назад" или "Другая тема"
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text='Другая тема', callback_data='back_to_tutorials')],
                [InlineKeyboardButton(text='🔙 Назад', callback_data='back_to_main')]
            ])
        )
    else:
        await bot.send_message(chat_id=callback_query.message.chat.id, text="Материалы по этой теме пока недоступны.")

@dp.callback_query(lambda c: c.data == 'back_to_tutorials')
async def back_to_tutorials(callback_query: types.CallbackQuery):
    """Возвращает к меню выбора темы."""
    await bot.answer_callback_query(callback_query.id)
    # Редактируем текущее сообщение (убираем инлайн-клавиатуру) и отправляем новое с обычной клавиатурой
    await bot.edit_message_text(
        chat_id=callback_query.message.chat.id,
        message_id=callback_query.message.message_id,
        text="Выберите тему для обучающих материалов:",
        reply_markup=None # Убираем инлайн-клавиатуру
    )
    # Отправляем новое сообщение с обычной клавиатурой
    await bot.send_message(
        chat_id=callback_query.message.chat.id,
        text="Или выберите действие:",
        reply_markup=main_menu_keyboard() # Теперь можно использовать ReplyKeyboardMarkup
    )


@dp.callback_query(lambda c: c.data == 'back_to_main')
async def back_to_main_callback(callback_query: types.CallbackQuery):
    """Возвращает к главному меню."""
    await bot.answer_callback_query(callback_query.id)
    # Редактируем текущее сообщение (убираем инлайн-клавиатуру) и отправляем новое с обычной клавиатурой
    await bot.edit_message_text(
        chat_id=callback_query.message.chat.id,
        message_id=callback_query.message.message_id,
        text="Выберите действие:",
        reply_markup=None # Убираем инлайн-клавиатуру
    )
    # Отправляем новое сообщение с обычной клавиатурой
    await bot.send_message(
        chat_id=callback_query.message.chat.id,
        text="Возвращаемся в главное меню.",
        reply_markup=main_menu_keyboard() # Теперь можно использовать ReplyKeyboardMarkup
    )
    
@dp.message(lambda message: message.text == '❓ Вопросы')
async def handle_questions(message: types.Message):
    keyboard = level_selection_keyboard()
    await bot.send_message(
        chat_id=message.chat.id,
        text="Выберите уровень сложности для вопросов:",
        reply_markup=keyboard
    )

@dp.message(lambda message: message.text in ['Новичок', 'Средний', 'Продвинутый'])
async def set_difficulty_and_ask(message: types.Message):
    user_id = message.from_user.id
    selected_level = message.text

    # Создаем маппинг из текста кнопки в уровень для БД
    level_map = {
        'Новичок': 'novice',
        'Средний': 'intermediate',
        'Продвинутый': 'advanced'
    }

    if selected_level in level_map:
        new_level = level_map[selected_level]
        update_user_level(user_id, new_level)
        await bot.send_message(chat_id=message.chat.id, text=f"Уровень сложности установлен на: {selected_level}\n")

        # Здесь можно вызвать функцию получения и отправки вопроса с инлайн-кнопками
        await ask_question_with_buttons(message, new_level)
    else:
        await bot.send_message(chat_id=message.chat.id, text="Пожалуйста, выберите уровень из предложенных.")

async def ask_question_with_buttons(message: types.Message, difficulty: str):
    """Отправляет вопрос с инлайн-кнопками для ответа."""
    # Простой пример выбора вопроса из фиксированного списка
    # В реальности, это будет SQL-запрос к БД
    available_questions = [q for q in QUESTIONS_DB if q["difficulty"] == difficulty]

    if not available_questions:
        await bot.send_message(chat_id=message.chat.id, text="Вопросы для выбранного уровня пока недоступны.")
        return

    # Выбираем случайный вопрос и его индекс в *отфильтрованном* списке
    selected_question = random.choice(available_questions)
    question_index = available_questions.index(selected_question)

    # Получаем оригинальные варианты и правильный ответ
    original_options = selected_question['options']
    correct_answer = selected_question['correct_answer']

    # Перемешиваем варианты для отображения
    shuffled_options = original_options.copy()
    random.shuffle(shuffled_options)

    # Отправляем вопрос с инлайн-кнопками
    sent_message = await bot.send_message(
        chat_id=message.chat.id,
        text=f"**Тема:** {selected_question['topic']}\n\n{selected_question['question_text']}",
        parse_mode='Markdown',
        reply_markup=create_question_inline_keyboard(original_options, shuffled_options, question_index)
    )

@dp.callback_query(lambda c: c.data.startswith('answer:'))
async def process_callback_answer(callback_query: types.CallbackQuery, state: FSMContext):
    """Обрабатывает нажатие на кнопку с вариантом ответа."""
    await bot.answer_callback_query(callback_query.id) # Отвечаем на callback

    # Разбор callback_data
    # Формат: answer:{question_index}:{original_option_index}
    try:
        _, question_index_str, original_option_index_str = callback_query.data.split(':', 2)
        question_index = int(question_index_str)
        original_option_index = int(original_option_index_str)
    except (ValueError, IndexError):
        # Если callback_data неправильного формата, игнорируем
        await bot.send_message(chat_id=callback_query.message.chat.id, text="Ошибка обработки ответа.")
        return

    # Получаем уровень пользователя для фильтрации вопросов
    user_level = get_user_level(callback_query.from_user.id)

    # Воссоздаем ту же логику фильтрации, что и при отправке вопроса
    available_questions_at_send_time = [q for q in QUESTIONS_DB if q["difficulty"] == user_level]

    if 0 <= question_index < len(available_questions_at_send_time):
        # Получаем оригинальный вопрос и его данные
        original_question = available_questions_at_send_time[question_index]
        original_options = original_question['options']
        correct_answer = original_question['correct_answer']

        # Проверим, что индекс варианта действителен
        if 0 <= original_option_index < len(original_options):
            # Найдем текст выбранного варианта в оригинальном списке
            user_answer = original_options[original_option_index]
            correct = user_answer == correct_answer

            if correct:
                response_text = f"✅ Правильно! Ответ: **{correct_answer}**"
            else:
                response_text = f"❌ Неверно. Вы выбрали: **{user_answer}**\nПравильный ответ: **{correct_answer}**"

            # Отправляем результат пользователю
            await bot.edit_message_text(
                chat_id=callback_query.message.chat.id,
                message_id=callback_query.message.message_id,
                text=callback_query.message.text + f"\n\n{response_text}",
                parse_mode='Markdown',
                reply_markup=None # Убираем кнопки
            )

            # Отправляем сообщение с предложением продолжить
            await bot.send_message(
                chat_id=callback_query.message.chat.id,
                text="Хотите продолжить? Выберите действие:",
                reply_markup=main_menu_keyboard()
            )
        else:
             # Индекс варианта вне диапазона (ошибка)
             await bot.edit_message_text(
                 chat_id=callback_query.message.chat.id,
                 message_id=callback_query.message.message_id,
                 text=callback_query.message.text + f"\n\n❌ Произошла ошибка при проверке ответа (индекс варианта).",
                 parse_mode='Markdown',
                 reply_markup=None
             )
             await bot.send_message(
                 chat_id=callback_query.message.chat.id,
                 text="Хотите продолжить? Выберите действие:",
                 reply_markup=main_menu_keyboard()
             )
    else:
         # Индекс вопроса вне диапазона (ошибка)
         await bot.edit_message_text(
             chat_id=callback_query.message.chat.id,
             message_id=callback_query.message.message_id,
             text=callback_query.message.text + f"\n\n❌ Произошла ошибка при проверке ответа (индекс вопроса).",
             parse_mode='Markdown',
             reply_markup=None
         )
         await bot.send_message(
             chat_id=callback_query.message.chat.id,
             text="Хотите продолжить? Выберите действие:",
             reply_markup=main_menu_keyboard()
         )

@dp.message(lambda message: message.text == '🎮 Мини-игры')
async def handle_games(message: types.Message):
    await bot.send_message(
        chat_id=message.chat.id,
        text="Выберите мини-игру:",
        reply_markup=quiz_menu_keyboard()
    )

@dp.message(lambda message: message.text == '📊 Прогресс')
async def show_progress(message: types.Message):
    # Пример получения прогресса из БД
    conn = sqlite3.connect('quiz_bot.db')
    c = conn.cursor()
    c.execute("SELECT progress FROM users WHERE id=?", (message.from_user.id,))
    result = c.fetchone()
    conn.close()
    progress_info = result[0] if result and result[0] else "Прогресс пока не начат."
    await bot.send_message(chat_id=message.chat.id, text=f"Ваш прогресс:\n{progress_info}")

@dp.message(lambda message: message.text == '🔙 Назад')
async def go_back_to_main(message: types.Message):
    await bot.send_message(
        chat_id=message.chat.id,
        text="Возвращаемся в главное меню.",
        reply_markup=main_menu_keyboard()
    )

@dp.message(lambda message: message.text == '✅ Правда или ложь?')
async def handle_true_or_false(message: types.Message, state: FSMContext):
    await bot.send_message(
        chat_id=message.chat.id,
        text="Приготовьтесь к игре 'Правда или ложь!'!",
    )
    await ask_true_or_false_question(message, state)

async def ask_true_or_false_question(message: types.Message, state: FSMContext):
    questions = [q for q in QUESTIONS_DB if q["topic"] == "fact_or_lie"]
    if not questions:
        await bot.send_message(message.chat.id, "Вопросы для игры 'Правда или ложь!' пока недоступны.", reply_markup=quiz_menu_keyboard())
        return

    question = random.choice(questions)
    # Сохраняем вопрос и правильный ответ в состоянии FSM
    await state.set_state(QuizState.waiting_for_answer)
    await state.update_data(current_question=question)

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Правда", callback_data="true_or_false_answer:Правда")],
        [InlineKeyboardButton(text="Ложь", callback_data="true_or_false_answer:Ложь")]
    ])
    
    await bot.send_message(
        message.chat.id,
        f"**Вопрос:**\n{question['question_text']}",
        reply_markup=keyboard,
        parse_mode='Markdown'
    )

@dp.callback_query(lambda c: c.data.startswith('true_or_false_answer:'))
async def process_true_or_false_answer(callback_query: types.CallbackQuery, state: FSMContext):
    await bot.answer_callback_query(callback_query.id)
    user_answer = callback_query.data.split(':')[1]
    
    data = await state.get_data()
    current_question = data.get('current_question')

    if not current_question:
        await callback_query.message.edit_text("Произошла ошибка. Вопрос не найден.")
        await state.clear()
        return

    correct_answer = current_question['correct_answer']
    
    response_text = ""
    if user_answer == correct_answer:
        response_text = f"✅ Верно! Это **{correct_answer}**."
    else:
        response_text = f"❌ Неверно. Вы выбрали **{user_answer}**, а правильный ответ: **{correct_answer}**."

    await callback_query.message.edit_text(
        f"{callback_query.message.text}\n\n{response_text}",
        parse_mode='Markdown',
        reply_markup=None
    )
    await state.clear()
    await asyncio.sleep(1) # Даем пользователю время прочитать ответ
    await bot.send_message(
        callback_query.message.chat.id,
        "Хотите сыграть еще или вернуться в меню?",
        reply_markup=quiz_menu_keyboard()
    )

# Запуск бота
async def main():
    init_db() # Инициализируем БД при запуске
    await dp.start_polling(bot)

if __name__ == '__main__':
    asyncio.run(main())