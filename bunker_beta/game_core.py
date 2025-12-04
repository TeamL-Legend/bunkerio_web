# game_core.py
import random
import asyncio

# --- БАЗА ХАРАКТЕРИСТИК И КАРТ (Необходимо скопировать из основного кода) ---
# (Для краткости, здесь только структура. Вам нужно скопировать полные списки)

PROFESSIONS = [...]
HEALTH = [...]
HOBBIES = [...]
LUGGAGE = [...]
FACTS = [...]
SPECIAL_CONDITIONS = [...]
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

CATASTROPHES = [...] # Полный список катастроф

# --- ХРАНИЛИЩЕ ДАННЫХ (API-сервер будет использовать это) ---
# games = {chat_id: GameLobby}
games = {} 

# --- КЛАСС ИГРОВОГО ЛОББИ (ОСТАВЛЯЕМ БЕЗ ИЗМЕНЕНИЙ) ---
class GameLobby:
    def __init__(self, chat_id, max_players):
        self.chat_id = chat_id
        self.players = {} 
        self.max_players = max_players
        self.catastrophe = None
        self.is_active = False
        
        # Параметры раунда
        self.round_num = 0
        self.turn_order = []
        self.current_turn_player_id = None
        self.turn_message_id = None 
        self.turn_task = None
        
        self.voters_count = 0
        self.votes = {} 
        self.vote_message_id = None

# --- ЧИСТАЯ ЛОГИКА ИГРЫ (Без запросов к Telegram) ---

def find_game_by_player_id(user_id):
    """Ищет активную игру, в которой участвует данный user_id."""
    return next((g for g in games.values() if user_id in g.players and g.is_active), None)

def generate_player_cards(game: GameLobby):
    """Генерирует уникальный набор карт для всех игроков."""
    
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
        # Обеспечиваем достаточное количество карт
        if len(card_list) < num_players:
            selected_cards = random.sample(card_list, len(card_list))
            selected_cards += random.choices(card_list, k=num_players - len(card_list))
            random.shuffle(selected_cards)
        else:
            selected_cards = random.sample(card_list, num_players)
        
        for i, user_id in enumerate(player_ids):
            card_info = {'category': category, 'value': selected_cards[i], 'revealed': False}
            game.players[user_id]['cards'].append(card_info)

# --- ЛОГИКА ФИНАЛА (НЕОБХОДИМО СКОПИРОВАТЬ ИЗ ПРЕДЫДУЩЕГО ОТВЕТА) ---

def check_survival_score(cards, catastrophe):
    # ... (скопировать тело функции)
    score = 0
    factors = []
    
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
    # ... (скопировать тело функции)
    if any("клаустрофобия" in c['value'].lower() for c in cards):
        return True, "Критический сбой: У одного из выживших **КЛАУСТРОФОБИЯ**. Жизнь в бункере невозможна."
    
    if any("ненавидит детей" in c['value'].lower() for c in cards) and any("беременность" in c['value'].lower() for c in cards):
        return True, "Критический сбой: Один из выживших **ненавидит детей**, а другой **беременен**. Конфликт неизбежен."

    return False, None


# В API-версии эта функция будет просто возвращать результат,
# а внешний код (API-сервер) будет его публиковать
def get_final_result(game: GameLobby):
    """Подсчитывает результаты финала и возвращает данные для публикации."""
    
    survivor_ids = [uid for uid, p in game.players.items() if p['active']]
    
    if len(survivor_ids) != 2:
        return {"status": "error", "message": "Не найдено ровно два выживших игрока."}

    s1_data = game.players[survivor_ids[0]]
    s2_data = game.players[survivor_ids[1]]
    all_cards = s1_data['cards'] + s2_data['cards']
    
    is_critical, fail_reason = check_critical_fails(all_cards)
    if is_critical:
        game.is_active = False
        return {
            "status": "critical_fail", 
            "reason": fail_reason,
            "catastrophe": game.catastrophe
        }

    total_score, score_factors = check_survival_score(all_cards, game.catastrophe)
    
    s1_gender = next((c['value'] for c in s1_data['cards'] if c['category'] == 'Пол'), None)
    s2_gender = next((c['value'] for c in s2_data['cards'] if c['category'] == 'Пол'), None)
    
    can_reproduce = (s1_gender != s2_gender) and \
                    (not any("беременность" in c['value'].lower() for c in s1_data['cards']) or \
                     not any("беременность" in c['value'].lower() for c in s2_data['cards']))
    
    if can_reproduce:
        total_score += 5
        score_factors.append("⭐️ Развитие: Совместимы для продолжения рода.")
    else:
        score_factors.append("⚠️ Развитие: Несовместимы для продолжения рода.")
    
    if total_score >= 10:
        result_status = "ПОБЕДА"
    elif total_score >= 3:
        result_status = "УСПЕХ"
    else:
        result_status = "НЕУДАЧА"

    game.is_active = False
    return {
        "status": result_status,
        "survivors": [s1_data['user_name'], s2_data['user_name']],
        "catastrophe": game.catastrophe,
        "total_score": total_score,
        "factors": score_factors
    }