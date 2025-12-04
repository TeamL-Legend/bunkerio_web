# api_server.py
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import random
import time
from game_core import (
    games, GameLobby, find_game_by_player_id, 
    generate_player_cards, get_final_result, 
    CATASTROPHES, ALL_CARDS_RAW
)

# --- КОНФИГУРАЦИЯ ---
TURN_TIME = 60 

app = FastAPI()

# Разрешаем CORS для вашего домена (или * для простоты разработки)
origins = [
    "http://localhost",
    "http://localhost:8000",
    # Здесь должен быть домен вашего Web App
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], # В продакшене замените на конкретный домен
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- СХЕМЫ ДАННЫХ ---
class GameJoinRequest(BaseModel):
    chat_id: int
    user_id: int
    user_name: str

class GameStartRequest(BaseModel):
    chat_id: int

class CardRevealRequest(BaseModel):
    user_id: int
    card_category: str # Категория, которую нужно вскрыть

class VoteRequest(BaseModel):
    voter_id: int
    target_id: int


# --- ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ API ---

def get_current_game_state(game: GameLobby):
    """Форматирует состояние игры для отправки в Web App."""
    
    players_list = [{"id": uid, "name": p['user_name'], "active": p['active']} 
                    for uid, p in game.players.items()]
    
    # Отправляем текущую очередь и статус для управления интерфейсом
    return {
        "chat_id": game.chat_id,
        "is_active": game.is_active,
        "catastrophe": game.catastrophe,
        "round_num": game.round_num,
        "players": players_list,
        "turn_order": game.turn_order,
        "current_turn_player_id": game.current_turn_player_id,
        "is_voting": game.voters_count > 0,
        "voters_remaining": game.voters_count
    }

def start_next_turn(game: GameLobby):
    """
    Продвигает очередь хода в чистой логике. 
    В реальной версии здесь нужен WebSocket для уведомления клиентов и бота.
    """
    
    # 1. Если очередь пуста, запускаем голосование
    if not game.turn_order:
        game.voters_count = len([p for p in game.players.values() if p['active']])
        game.current_turn_player_id = None
        return {"action": "start_voting"}

    # 2. Получаем следующего игрока
    current_player_id = game.turn_order[0]
    player_data = game.players.get(current_player_id)
    
    unrevealed_cards = [c for c in player_data['cards'] if not c['revealed']]
    
    # 3. Если у игрока нет карт, пропускаем его
    if not unrevealed_cards:
        game.turn_order.pop(0) # Удаляем из очереди
        return start_next_turn(game) # Рекурсивно вызываем следующего
    
    # 4. Устанавливаем ход
    game.current_turn_player_id = current_player_id
    # Тут должна быть логика таймера, которая сама вызывает start_next_turn(game) по истечении TURN_TIME
    
    return {"action": "turn_started", "player_id": current_player_id}


# --- API ЭНДПОИНТЫ ---

@app.get("/status/{chat_id}")
async def get_game_status(chat_id: int):
    """Возвращает текущее состояние игры."""
    if chat_id not in games:
        raise HTTPException(status_code=404, detail="Game not found")
    
    game = games[chat_id]
    
    # Если игра закончена, возвращаем результат финала
    if not game.is_active and game.round_num > 0:
        return get_final_result(game)

    return get_current_game_state(game)


@app.post("/join")
async def join_game(request: GameJoinRequest):
    """Обрабатывает вступление в игру."""
    if request.chat_id not in games:
        raise HTTPException(status_code=400, detail="Lobby not initialized")
        
    game = games[request.chat_id]
    
    if request.user_id in game.players:
        return {"status": "already_joined"}
        
    if len(game.players) >= game.max_players:
        raise HTTPException(status_code=403, detail="Lobby full")

    game.players[request.user_id] = {'user_name': request.user_name, 'cards': [], 'active': False}
    # В реальной версии здесь нужно уведомить Telegram-бота об изменении лобби
    return {"status": "joined", "current_players": len(game.players)}


@app.post("/start")
async def start_game(request: GameStartRequest):
    """Запускает игру и первый раунд."""
    if request.chat_id not in games or games[request.chat_id].is_active:
        raise HTTPException(status_code=400, detail="Game not found or already active")
    
    game = games[request.chat_id]
    
    if len(game.players) < 4:
        raise HTTPException(status_code=400, detail="Not enough players (min 4)")

    game.is_active = True
    game.catastrophe = random.choice(CATASTROPHES)
    
    for player_id in game.players:
        game.players[player_id]['active'] = True
    
    # 1. Генерация карт
    generate_player_cards(game)
    
    # 2. Начало раунда
    game.round_num = 1
    game.turn_order = [uid for uid, p in game.players.items() if p['active']]
    random.shuffle(game.turn_order)
    
    start_next_turn(game) # Запускаем первый ход
    
    # В реальной версии здесь нужно уведомить Telegram-бота о начале игры и катастрофе
    return {"status": "started", "state": get_current_game_state(game)}


@app.get("/player_cards/{user_id}")
async def get_player_cards_api(user_id: int):
    """Возвращает персональные карты игрока."""
    game = find_game_by_player_id(user_id)
    if not game:
        raise HTTPException(status_code=404, detail="Player not in active game")

    player_data = game.players[user_id]
    
    # Создаем структурированный список доступных действий
    unrevealed_options = [
        {"category": c['category'], "value": c['value']}
        for c in player_data['cards'] if not c['revealed']
    ]
    
    return {
        "cards": player_data['cards'],
        "unrevealed_options": unrevealed_options
    }


@app.post("/reveal")
async def reveal_card(request: CardRevealRequest):
    """Обрабатывает вскрытие карты игроком."""
    game = find_game_by_player_id(request.user_id)
    
    if not game or game.current_turn_player_id != request.user_id:
        raise HTTPException(status_code=403, detail="Not your turn or game inactive")
    
    player_data = game.players[request.user_id]
    chosen_card = None
    
    # Ищем и вскрываем карту
    for card in player_data['cards']:
        if card['category'] == request.card_category and not card['revealed']:
            card['revealed'] = True
            chosen_card = card
            break

    if not chosen_card:
        raise HTTPException(status_code=400, detail="Card not found or already revealed")
        
    # Завершаем текущий ход
    game.current_turn_player_id = None
    game.turn_order.pop(0)
    
    # Запускаем следующий ход/голосование
    next_action = start_next_turn(game)
    
    # В реальной версии здесь нужно уведомить Telegram-бота об вскрытой карте
    return {"status": "revealed", "card": chosen_card, "next_action": next_action}


@app.post("/vote")
async def process_vote_api(request: VoteRequest):
    """Обрабатывает голосование."""
    game = find_game_by_player_id(request.voter_id)
    if not game or game.voters_count <= 0 or request.voter_id in game.votes:
        raise HTTPException(status_code=403, detail="Cannot vote now.")
    
    if not game.players.get(request.target_id, {}).get('active'):
        raise HTTPException(status_code=400, detail="Target is inactive.")

    game.votes[request.voter_id] = request.target_id
    game.voters_count -= 1
    
    if game.voters_count <= 0:
        # Голосование завершено, подсчитываем голоса
        vote_totals = {}
        for target_id in game.votes.values():
            vote_totals[target_id] = vote_totals.get(target_id, 0) + 1
            
        eliminated_id = max(vote_totals, key=vote_totals.get)
        eliminated_player = game.players[eliminated_id]
        eliminated_player['active'] = False
        
        active_remaining = len([p for p in game.players.values() if p['active']])
        
        if active_remaining == 2:
            return {"status": "voting_finished", "eliminated": eliminated_player['user_name'], "next": "end_game"}
        else:
            # Запускаем новый раунд
            game.round_num += 1
            game.votes = {}
            game.voters_count = 0
            
            game.turn_order = [uid for uid, p in game.players.items() if p['active']]
            random.shuffle(game.turn_order)
            next_action = start_next_turn(game)
            
            return {"status": "voting_finished", "eliminated": eliminated_player['user_name'], "next": next_action}
        
    return {"status": "vote_received", "voters_remaining": game.voters_count}