import asyncio
import logging
import random
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

# --- КОНФИГУРАЦИЯ ---
API_TOKEN = '8437433627:AAGjexlLMVNl1GRUZhziHpvZ5ljb9H2myd8' 
TURN_TIME = 90      # Время на ход игрока в секундах
VOTING_TIME = 300    # Длительность голосования в секундах

logging.basicConfig(level=logging.INFO)
bot = Bot(token=API_TOKEN)
dp = Dispatcher()

# --- БАЗА ХАРАКТЕРИСТИК И КАРТ ---

PROFESSIONS = [
    "Ветеринар", "Учитель истории", "Оператор крана", "Фермер-пчеловод", 
    "Программист (Junior)", "Военный связист", "Визажист", "Политик (бывший)",
    "Шеф-повар", "Безработный художник", "Механик", "Астрофизик"
]
HEALTH = [
    "Группа крови IV, Резус отрицательный", "Сильная аллергия на пыльцу", 
    "Хроническая бессонница", "Отсутствует один глаз (протез)", 
    "Полностью здоров, спортсмен", "Слабый иммунитет", "Протез коленного сустава",
    "Непереносимость лактозы"
]
HOBBIES = [
    "Охота и рыболовство", "Оригами", "Собирание лекарственных трав", 
    "Радиолюбительство", "Коллекционирование оружия", "Кулинария", "Ремонт электроники",
    "Садоводство"
]
LUGGAGE = [
    "Ящик консервов на 10 дней", "Полный набор хирургических инструментов", 
    "100 литров бензина", "Радиостанция дальнего радиуса действия", 
    "Семена и инструменты для огорода", "10 бутылок дорогого виски", "Запас антибиотиков",
    "Книга о выживании в дикой природе"
]
FACTS = [
    "Знает три иностранных языка", "Был в тюрьме за мошенничество", 
    "Умеет водить грузовик", "Не умеет читать (скрывает это)", 
    "Обладает навыками самообороны", "Крайне суеверен", "Кандидат наук"
]
SPECIAL_CONDITIONS = [
    "Клаустрофобия (паника в маленьких помещениях)", "Беременность (5 месяцев)", 
    "У него есть секретный план эвакуации", "Требует 3 литра воды в день", 
    "Имеет иммунитет к легким вирусам", "Ненавидит детей", "Владеет навыками бартера"
]
AGES = list(range(18, 66))
GENDERS = ["Мужчина", "Женщина"]

ALL_CARDS_RAW = {
    "Профессия": PROFESSIONS,
    "Здоровье": HEALTH,
    "Хобби": HOBBIES,
    "Багаж": LUGGAGE,
    "Факт": FACTS,
    "Особые условия": SPECIAL_CONDITIONS
}

CATASTROPHES = [
    "Ядерная война: Радиационное заражение обширно, бункер рассчитан на 1 год.",
    "Глобальная пандемия (Вирус 'Зет'): Штамм передается воздушно-капельным путем. Неизвестно, есть ли иммунитет.",
    "Падение астероида: Планета покрыта пылью, температура резко упала. Нужна энергия и свет.",
    "Экологическая катастрофа (Суперштормы): Земля затоплена, поверхность непригодна для жизни, воздух токсичен.",
    "Восстание ИИ: Электроника и роботы стали враждебными, бункер должен быть полностью автономен и защищен от сигналов."
]

# --- ХРАНИЛИЩЕ ДАННЫХ ---
games = {} 

# --- КЛАСС ИГРОВОГО ЛОББИ ---
class GameLobby:
    def __init__(self, chat_id, max_players):
        self.chat_id = chat_id
        self.players = {} 
        self.max_players = max_players
        self.catastrophe = None
        self.is_active = False
        
        # Параметры раунда
        self.round_num = 0
        self.turn_order = []          # Список ID игроков на текущий раунд
        self.current_turn_player_id = None
        self.turn_message_id = None   # ID сообщения для активного таймера
        self.turn_task = None         # Для отмены текущего таймера хода
        
        self.voters_count = 0
        self.votes = {} 
        self.vote_message_id = None

# --- ФУНКЦИИ ИГРОВОЙ ЛОГИКИ ---

def find_game_by_player_id(user_id):
    """Ищет активную игру, в которой участвует данный user_id."""
    return next((g for g in games.values() if user_id in g.players and g.is_active), None)

async def distribute_cards(game: 'GameLobby', bot: Bot):
    """Генерирует и рассылает карты (только один раз)."""
    
    player_ids = list(game.players.keys())
    num_players = len(player_ids)
    
    # 1. Генерация обязательных простых характеристик
    for user_id in player_ids:
        player_cards = []
        age = random.choice(AGES)
        player_cards.append({'category': 'Возраст', 'value': f"{age} лет", 'revealed': False})
        gender = random.choice(GENDERS)
        player_cards.append({'category': 'Пол', 'value': gender, 'revealed': False})
        game.players[user_id]['cards'] = player_cards

    # 2. Генерация уникальных карт
    for category, card_list in ALL_CARDS_RAW.items():
        if len(card_list) < num_players:
            selected_cards = random.sample(card_list, len(card_list))
            selected_cards += random.choices(card_list, k=num_players - len(card_list))
            random.shuffle(selected_cards)
        else:
            selected_cards = random.sample(card_list, num_players)
        
        for i, user_id in enumerate(player_ids):
            card_info = {'category': category, 'value': selected_cards[i], 'revealed': False}
            game.players[user_id]['cards'].append(card_info)

    # 3. Рассылка карт
    for user_id, player_data in game.players.items():
        card_text = "\n".join([f"**{c['category']}**: {c['value']}" for c in player_data['cards']])
        message_text = (
            "📄 **ТВОЯ КАРТОЧКА ВЫЖИВШЕГО** 📄\n\n"
            f"**КАТАСТРОФА:** {game.catastrophe}\n\n"
            "Эту информацию нельзя раскрывать полностью!\n\n"
            f"{card_text}"
        )
        try:
            await bot.send_message(
                chat_id=user_id, 
                text=message_text, 
                parse_mode="Markdown"
            )
        except Exception:
            await bot.send_message(
                chat_id=game.chat_id, 
                text=f"⚠️ Игрок **{player_data['user_name']}** не получил карту! Напишите боту /start.", 
                parse_mode="Markdown"
            )


async def start_round(game: 'GameLobby', bot: Bot):
    """Начинает новый раунд и формирует очередь ходов."""
    
    game.round_num += 1
    game.votes = {}
    
    active_players = [uid for uid, p in game.players.items() if p['active']]
    
    if len(active_players) < 2:
        # Если осталось меньше двух, игра должна была закончиться раньше, но на всякий случай
        await bot.send_message(game.chat_id, "Осталось слишком мало игроков. Финал игры!")
        await end_game(game, bot) # Вызываем финал
        return

    # Формируем порядок хода
    game.turn_order = active_players.copy()
    random.shuffle(game.turn_order) # Перемешиваем порядок ходов
    
    await bot.send_message(
        chat_id=game.chat_id,
        text=f"🔥 **РАУНД {game.round_num} НАЧАЛСЯ!** 🔥\n\n"
             f"**ЗАДАЧА:** Все активные игроки по очереди должны открыть по ОДНОЙ новой характеристике."
    )
    
    # Запускаем первый ход
    await start_turn(game, bot)


async def start_turn(game: 'GameLobby', bot: Bot):
    """Начинает ход для текущего игрока."""
    
    if not game.turn_order:
        # Очередь пуста, все вскрыли карты
        await bot.send_message(game.chat_id, "Все игроки вскрыли карты в этом раунде. Переходим к голосованию.")
        await start_voting(game, bot)
        return

    # Проверка, есть ли у текущего игрока еще нераскрытые карты
    current_player_id = game.turn_order[0]
    player_data = game.players.get(current_player_id)
    
    unrevealed_cards = [c for c in player_data['cards'] if not c['revealed']]
    
    if not unrevealed_cards:
        # У игрока нет карт, пропускаем его ход и переходим к следующему
        await bot.send_message(
            game.chat_id, 
            f"🚶 Игрок **{player_data['user_name']}** пропускает ход, так как у него закончились карты.",
            parse_mode="Markdown"
        )
        game.turn_order.pop(0)
        # Рекурсивный вызов для следующего игрока
        await start_turn(game, bot)
        return

    # Устанавливаем текущего игрока
    game.current_turn_player_id = current_player_id
    
    # 1. Отправляем сообщение в общий чат и сохраняем ID для таймера
    turn_message = await bot.send_message(
        chat_id=game.chat_id,
        text=f"📢 **ХОД ИГРОКА:** **{player_data['user_name']}**! \n"
             f"Времени осталось: {TURN_TIME} секунд.",
        parse_mode="Markdown"
    )
    game.turn_message_id = turn_message.message_id
    
    # 2. Отправляем кнопки в ЛС
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=c['category'], callback_data=f"reveal_{i}") for i, c in enumerate(unrevealed_cards)]
    ])
    
    try:
        await bot.send_message(
            chat_id=current_player_id,
            text=f"**ТВОЙ ХОД!** Выбери, какую характеристику ты хочешь открыть:",
            reply_markup=keyboard,
            parse_mode="Markdown"
        )
    except Exception:
        # Если не можем отправить ЛС, пропускаем игрока и переходим к следующему
        await bot.send_message(game.chat_id, f"⚠️ Игрок **{player_data['user_name']}** не отвечает в ЛС, ход пропущен.")
        game.turn_order.pop(0)
        await start_turn(game, bot)
        return
    
    # 3. Запускаем активный таймер
    game.turn_task = asyncio.create_task(turn_timer(game, bot))


async def turn_timer(game: 'GameLobby', bot: Bot):
    """Активный таймер хода с обновлением сообщения."""
    
    for i in range(TURN_TIME, 0, -5): # Обновляем каждые 5 секунд
        await asyncio.sleep(5)
        
        # Проверяем, не сменился ли ход
        if game.turn_task is None or game.turn_task.done():
            return
            
        try:
            await bot.edit_message_text(
                chat_id=game.chat_id,
                message_id=game.turn_message_id,
                text=f"📢 **ХОД ИГРОКА:** **{game.players[game.current_turn_player_id]['user_name']}**! \n"
                     f"Времени осталось: {max(0, i - 5)} секунд.",
                parse_mode="Markdown"
            )
        except Exception:
            logging.error("Failed to update turn timer message.")
            return

    # Время истекло
    try:
        await bot.edit_message_text(
            chat_id=game.chat_id,
            message_id=game.turn_message_id,
            text=f"⌛️ **ХОД ПРОПУЩЕН:** Игрок **{game.players[game.current_turn_player_id]['user_name']}** не успел вскрыть карту! "
                 f"Время на обсуждение истекло.",
            parse_mode="Markdown"
        )
    except Exception:
        pass
        
    # Сбрасываем текущий ход и переходим к следующему
    game.current_turn_player_id = None
    game.turn_order.pop(0)
    await start_turn(game, bot)


async def start_voting(game: 'GameLobby', bot: Bot):
    """Начинает фазу голосования."""
    
    if game.turn_task and not game.turn_task.done():
        game.turn_task.cancel()
        game.turn_task = None
    
    active_players = [uid for uid, p in game.players.items() if p['active']]
    game.voters_count = len(active_players)
    
    if game.voters_count < 2:
        await bot.send_message(game.chat_id, "Игра окончена. Недостаточно игроков для голосования.")
        await end_game(game, bot)
        return

    buttons = [
        InlineKeyboardButton(text=p['user_name'], callback_data=f"vote_{uid}")
        for uid, p in game.players.items() if p['active']
    ]
    keyboard = InlineKeyboardMarkup(inline_keyboard=[buttons[i:i + 2] for i in range(0, len(buttons), 2)])

    vote_message = await bot.send_message(
        chat_id=game.chat_id,
        text=f"🗳️ **ГОЛОСОВАНИЕ!** У вас есть {VOTING_TIME} секунд, чтобы анонимно выбрать, кого изгнать.\n"
             f"Осталось проголосовать: **{game.voters_count}**",
        reply_markup=keyboard,
        parse_mode="Markdown"
    )
    game.vote_message_id = vote_message.message_id 
    
    asyncio.create_task(voting_timer(game, bot))


async def voting_timer(game: 'GameLobby', bot: Bot):
    """Считает голоса после таймера."""
    await asyncio.sleep(VOTING_TIME)
    await count_votes(game, bot)


def check_survival_score(cards, catastrophe):
    """Оценивает шансы на выживание на основе баллов."""
    score = 0
    factors = []
    
    # 1. Оценка здоровья
    health_issues = 0
    for card in cards:
        if card['category'] == 'Здоровье':
            if 'здоров' in card['value'].lower() or 'спортсмен' in card['value'].lower():
                score += 3
                factors.append("✅ Здоровье: Отличное здоровье.")
            elif 'аллергия' in card['value'].lower() or 'слабый' in card['value'].lower() or 'хроническая' in card['value'].lower():
                health_issues += 1
    
    if health_issues > 1:
        score -= 5
        factors.append("❌ Здоровье: Множество проблем со здоровьем.")
    elif health_issues > 0:
        score -= 2
        factors.append("⚠️ Здоровье: Есть одна проблема со здоровьем.")

    # 2. Оценка ресурсов (Багаж) vs Катастрофа
    has_food = any("консервов" in c['value'].lower() for c in cards)
    has_medicine = any("антибиотиков" in c['value'].lower() or "хирургических" in c['value'].lower() for c in cards)
    has_tech = any("радиостанция" in c['value'].lower() or "электроники" in c['value'].lower() for c in cards)
    
    if has_food:
        score += 3
        factors.append("✅ Ресурсы: Есть запас еды.")
    if has_medicine:
        score += 3
        factors.append("✅ Ресурсы: Есть медикаменты.")
        
    if "радиационное заражение" in catastrophe.lower() and has_medicine:
        score += 2 
    if ("пандемия" in catastrophe.lower() or "экологическая катастрофа" in catastrophe.lower()) and has_tech:
        score += 1
    if "падение астероида" in catastrophe.lower() and has_tech:
        score += 2 

    # 3. Оценка навыков (Профессия/Хобби/Факт)
    for card in cards:
        if card['category'] in ['Профессия', 'Хобби', 'Факт']:
            if 'фермер' in card['value'].lower() or 'садоводство' in card['value'].lower() or 'повар' in card['value'].lower():
                score += 3
                factors.append("✅ Навыки: Есть жизненно важные навыки (еда).")
            elif 'механик' in card['value'].lower() or 'электроники' in card['value'].lower() or 'военный' in card['value'].lower():
                score += 2
                factors.append("✅ Навыки: Есть технические/защитные навыки.")

    return score, factors


def check_critical_fails(cards):
    """Проверяет критические факторы, которые немедленно ведут к проигрышу."""
    
    if any("клаустрофобия" in c['value'].lower() for c in cards):
        return True, "Критический сбой: У одного из выживших **КЛАУСТРОФОБИЯ**. Жизнь в бункере невозможна."
    
    if any("ненавидит детей" in c['value'].lower() for c in cards) and any("беременность" in c['value'].lower() for c in cards):
        return True, "Критический сбой: Один из выживших **ненавидит детей**, а другой **беременен**. Конфликт неизбежен."

    return False, None


async def end_game(game: 'GameLobby', bot: Bot):
    """Выполняет финальную проверку и объявляет результат игры."""
    
    survivor_ids = [uid for uid, p in game.players.items() if p['active']]
    
    if len(survivor_ids) != 2:
        await bot.send_message(game.chat_id, "Ошибка финала: Не найдено ровно два выживших игрока.")
        game.is_active = False
        return

    s1_data = game.players[survivor_ids[0]]
    s2_data = game.players[survivor_ids[1]]
    
    all_cards = s1_data['cards'] + s2_data['cards']
    
    # --- 1. КРИТИЧЕСКИЕ ПРОВАЛЫ ---
    is_critical, fail_reason = check_critical_fails(all_cards)
    if is_critical:
        await bot.send_message(
            game.chat_id,
            f"☠️ **ФИНАЛЬНЫЙ ПРОВАЛ!** ☠️\n\n"
            f"**КАТАСТРОФА:** {game.catastrophe}\n\n"
            f"**ПРИЧИНА:** {fail_reason}\n\n"
            f"Выживание **НЕВОЗМОЖНО**. Игра окончена."
        )
        game.is_active = False
        return

    # --- 2. БАЛЛОВАЯ ОЦЕНКА ---
    total_score, score_factors = check_survival_score(all_cards, game.catastrophe)
    
    # --- 3. РАЗМНОЖЕНИЕ ---
    s1_gender = next((c['value'] for c in s1_data['cards'] if c['category'] == 'Пол'), None)
    s2_gender = next((c['value'] for c in s2_data['cards'] if c['category'] == 'Пол'), None)
    
    # Проверка на однополую пару или двойную беременность
    can_reproduce = (s1_gender != s2_gender) and \
                    (not any("беременность" in c['value'].lower() for c in s1_data['cards']) or \
                     not any("беременность" in c['value'].lower() for c in s2_data['cards']))
    
    if can_reproduce:
        total_score += 5
        score_factors.append("⭐️ Развитие: Совместимы для продолжения рода.")
    else:
        score_factors.append("⚠️ Развитие: Несовместимы для продолжения рода (однополая пара или двойная беременность).")
    
    # --- 4. АНАЛИЗ РЕЗУЛЬТАТА ---
    
    if total_score >= 10:
        result = "🔥 **ПОБЕДА!** Ваши характеристики **идеально** подходят для выживания в течение длительного времени."
        status = "ВЫЖИВШИЕ!"
    elif total_score >= 3:
        result = "📈 **ВЫЖИВАНИЕ ВОЗМОЖНО.** Ваши шансы высоки, но придется столкнуться с трудностями."
        status = "УСПЕХ!"
    else:
        result = "📉 **ПОРАЖЕНИЕ.** У вас критически не хватает ресурсов или навыков. Выживание **маловероятно**."
        status = "НЕУДАЧА!"

    final_message = (
        f"**ФИНАЛ!** 🥳\n\n"
        f"**ВЫЖИВШИЕ:** {s1_data['user_name']} и {s2_data['user_name']}\n"
        f"**КАТАСТРОФА:** {game.catastrophe}\n\n"
        f"--- **АНАЛИЗ** ---\n"
        f"{'\n'.join(score_factors)}\n"
        f"**ОБЩИЙ БАЛЛ СОВМЕСТИМОСТИ:** {total_score}\n\n"
        f"--- **РЕЗУЛЬТАТ** ---\n"
        f"{result}\n\n"
        f"**ИТОГ:** {status}"
    )
    
    await bot.send_message(game.chat_id, final_message, parse_mode="Markdown")
    game.is_active = False # Завершение игры


async def count_votes(game: 'GameLobby', bot: Bot):
    """Подсчитывает голоса и объявляет результат."""
    
    try:
        await bot.edit_message_reply_markup(game.chat_id, game.vote_message_id, reply_markup=None)
    except Exception:
        pass 
        
    if not game.votes:
        await bot.send_message(game.chat_id, "Никто не проголосовал! Раунд завершается без изгнания.")
        await start_round(game, bot)
        return
        
    vote_totals = {}
    for target_id in game.votes.values():
        vote_totals[target_id] = vote_totals.get(target_id, 0) + 1
        
    eliminated_id = max(vote_totals, key=vote_totals.get)
    eliminated_player = game.players[eliminated_id]
    
    eliminated_player['active'] = False
    
    await bot.send_message(
        game.chat_id,
        f"🚨 **ИТОГИ ГОЛОСОВАНИЯ!** 🚨\n\n"
        f"Большинство проголосовало за **{eliminated_player['user_name']}** ({vote_totals.get(eliminated_id)} голосов).\n"
        f"**{eliminated_player['user_name']} ИЗГНАН ИЗ БУНКЕРА!**",
        parse_mode="Markdown"
    )

    # ЛОГИКА ПЕРЕХОДА К ФИНАЛУ
    if len([p for p in game.players.values() if p['active']]) == 2:
        await bot.send_message(game.chat_id, "Остались только двое! **ФИНАЛ ИГРЫ!** Приступаем к оценке шансов выживания...")
        await end_game(game, bot)
    else:
        await start_round(game, bot)


# --- ХЭНДЛЕРЫ ---

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    await message.answer("Привет! Я бот для игры в Бункер.\n"
                         "Чтобы создать лобби, введи: /create <кол-во игроков>\n"
                         "Например: /create 10\n\n"
                         "**ВАЖНО:** Для работы в группе отключи Режим конфиденциальности в @BotFather.")

@dp.message(Command("create"))
async def cmd_create_game(message: types.Message):
    args = message.text.split()
    if len(args) < 2 or not args[1].isdigit():
        await message.answer("⚠️ Укажите количество мест цифрой.\nПример: `/create 10`", parse_mode="Markdown")
        return

    max_slots = int(args[1])
    if max_slots < 4 or max_slots > 20: 
        await message.answer("⚠️ Количество игроков должно быть от 4 до 20.")
        return

    if message.chat.id in games and games[message.chat.id].is_active:
        await message.answer("⚠️ Игра в этом чате уже активна! Сначала завершите ее.")
        return

    games[message.chat.id] = GameLobby(message.chat.id, max_slots)
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Вступить в игру", callback_data="join_game")],
        [InlineKeyboardButton(text="🚀 Начать игру", callback_data="start_game")]
    ])

    await message.answer(
        f"☢️ **НОВАЯ ИГРА: БУНКЕР** ☢️\n\n"
        f"Мест всего: **{max_slots}**\n"
        f"Игроков сейчас: **0**\n\n"
        f"Жмите кнопку ниже, чтобы занять место!",
        reply_markup=keyboard,
        parse_mode="Markdown"
    )

@dp.callback_query(F.data == "join_game")
async def process_join(callback: types.CallbackQuery):
    chat_id = callback.message.chat.id
    user_id = callback.from_user.id
    user_name = callback.from_user.first_name

    if chat_id not in games:
        await callback.answer("Игра не найдена или уже закончилась.", show_alert=True)
        return

    game = games[chat_id]

    if user_id in game.players:
        await callback.answer("Ты уже в списке!", show_alert=True)
        return

    if len(game.players) >= game.max_players:
        await callback.answer("Мест больше нет! 😱", show_alert=True)
        return

    game.players[user_id] = {'user_name': user_name, 'cards': [], 'active': False}
    
    current_players = len(game.players)
    players_list = "\n".join([f"- {p['user_name']}" for p in game.players.values()])
    
    new_text = (
        f"☢️ **НОВАЯ ИГРА: БУНКЕР** ☢️\n\n"
        f"Мест всего: **{game.max_players}**\n"
        f"Игроков сейчас: **{current_players}**\n\n"
        f"Список выживших:\n{players_list}\n\n"
        f"Жмите кнопку ниже, чтобы занять место!"
    )

    await callback.message.edit_text(
        text=new_text,
        reply_markup=callback.message.reply_markup,
        parse_mode="Markdown"
    )
    await callback.answer("Ты записан в бункер!")

@dp.callback_query(F.data.startswith("reveal_"))
async def process_card_reveal(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    game = find_game_by_player_id(user_id)
    
    if not game or game.current_turn_player_id != user_id:
        await callback.answer("Сейчас не ваш ход.", show_alert=True)
        return
        
    if game.turn_task:
        game.turn_task.cancel()
        game.turn_task = None

    player_data = game.players[user_id]
    card_index = int(callback.data.split('_')[1])
    unrevealed_cards = [c for c in player_data['cards'] if not c['revealed']]
    
    if card_index < len(unrevealed_cards):
        chosen_card = unrevealed_cards[card_index]
        for card in player_data['cards']:
            if card['category'] == chosen_card['category']:
                card['revealed'] = True
                break
        
        try:
            await bot.edit_message_text(
                chat_id=game.chat_id,
                message_id=game.turn_message_id,
                text=f"✅ **ХОД ЗАВЕРШЕН!** Игрок **{player_data['user_name']}** раскрыл карту.",
                parse_mode="Markdown"
            )
        except Exception:
            pass 

        await bot.send_message(
            chat_id=game.chat_id,
            text=f"📢 **{player_data['user_name']}** раскрывает свою характеристику:\n"
                 f"**{chosen_card['category']}:** {chosen_card['value']}",
            parse_mode="Markdown"
        )
        
        await callback.answer("Карта вскрыта!")
        
        if game.turn_order:
            game.turn_order.pop(0) 
        
        game.current_turn_player_id = None
        
        # Удаляем кнопки из ЛС и переходим к следующему ходу
        await callback.message.edit_reply_markup(reply_markup=None)
        await start_turn(game, bot)
            
    else:
        await callback.answer("Ошибка выбора карты.", show_alert=True)
        
    if callback.message.reply_markup:
        await callback.message.edit_reply_markup(reply_markup=None)


@dp.callback_query(F.data.startswith("vote_"))
async def process_vote(callback: types.CallbackQuery):
    voter_id = callback.from_user.id
    target_id_str = callback.data.split('_')[1]
    target_id = int(target_id_str)
    
    game = find_game_by_player_id(voter_id)
    if not game:
        await callback.answer("Игра не активна.", show_alert=True)
        return
        
    if not game.players[voter_id]['active']:
        await callback.answer("Вы исключены и не можете голосовать.", show_alert=True)
        return
        
    if voter_id in game.votes:
        await callback.answer("Вы уже проголосовали в этом раунде.", show_alert=True)
        return
        
    game.votes[voter_id] = target_id
    game.voters_count -= 1
    
    await callback.answer("Ваш голос принят (Анонимно).")

    if game.voters_count <= 0:
        await callback.message.edit_reply_markup(reply_markup=None)
        await callback.message.edit_text(callback.message.text.split('\n')[0] + "\n\n**ГОЛОСОВАНИЕ ЗАВЕРШЕНО!** Подсчет голосов...", parse_mode="Markdown")
        await count_votes(game, bot)
    else:
        voted = len(game.votes)
        total_active = len([p for p in game.players.values() if p['active']])
        remaining = total_active - voted
        
        new_text = f"🗳️ **ГОЛОСОВАНИЕ!** У вас есть {VOTING_TIME} секунд, чтобы анонимно выбрать, кого изгнать.\n"
        f"Проголосовало: **{voted}** из **{total_active}**"
        
        await callback.message.edit_text(new_text, reply_markup=callback.message.reply_markup, parse_mode="Markdown")


@dp.callback_query(F.data == "start_game")
async def process_start(callback: types.CallbackQuery):
    chat_id = callback.message.chat.id
    if chat_id not in games:
        await callback.answer("Игра не найдена.", show_alert=True)
        return
    
    game = games[chat_id]
    
    if len(game.players) < 4:
        await callback.answer("Минимум 4 человека для начала игры!", show_alert=True)
        return

    cards_exist = any('cards' in p and p['cards'] for p in game.players.values())
    
    game.is_active = True
    for player_id in game.players:
        game.players[player_id]['active'] = True

    if game.catastrophe is None:
        game.catastrophe = random.choice(CATASTROPHES)
    
    if not cards_exist:
        await distribute_cards(game, bot)

    await start_round(game, bot)

    await callback.message.edit_text(
        f"☢️ **БУНКЕР ЗАПЕЧАТАН!** ☢️\n\n"
        f"🔥 **КАТАСТРОФА:** {game.catastrophe} 🔥\n\n"
        f"Игра началась!\n"
        f"Игроков: {len(game.players)}\n\n"
        f"**Следите за групповым чатом!** Там будет объявлен первый игрок.",
        parse_mode="Markdown"
    )
    
    await callback.answer("Игра началась!")

# --- ЗАПУСК БОТА ---

async def main():
    await bot.delete_webhook(drop_pending_updates=True) 
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())