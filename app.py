from flask import Flask, render_template, request, redirect, url_for
from flask_socketio import SocketIO, emit, join_room
import random
import string

app = Flask(__name__)
app.config["SECRET_KEY"] = "local-codenames-secret"
socketio = SocketIO(app, cors_allowed_origins="*")

WORDS = [
    "APPLE", "BRIDGE", "GHOST", "LASER", "PIRATE",
    "MOON", "ENGINE", "CROWN", "SHADOW", "FOREST",
    "ROBOT", "TOWER", "BOTTLE", "PLANET", "DRAGON",
    "MAGNET", "SWORD", "TICKET", "WINDOW", "SATURN",
    "BUTTON", "ANCHOR", "ROCKET", "CAMEL", "DIAMOND",
    "NEEDLE", "SERVER", "JUNGLE", "CASTLE", "FALCON",
    "SCHOOL", "POCKET", "SIGNAL", "MIRROR", "COMET",
    "BATTERY", "HARBOR", "DESERT", "HELMET", "CABLE"
]

ASSIGNMENTS = {
    "spectator",
    "red_spymaster",
    "red_player",
    "blue_spymaster",
    "blue_player"
}

rooms = {}
sid_to_client = {}

def make_room_code(length=4):
    alphabet = string.ascii_uppercase
    while True:
        code = "".join(random.choice(alphabet) for _ in range(length))
        if code not in rooms:
            return code

def shuffle_assignments(player_ids):
    ids = list(player_ids)
    random.shuffle(ids)
    result = {player_id: "spectator" for player_id in ids}

    if len(ids) < 4:
        return result

    red_spymaster = ids[0]
    blue_spymaster = ids[1]
    remaining = ids[2:]

    result[red_spymaster] = "red_spymaster"
    result[blue_spymaster] = "blue_spymaster"

    midpoint = len(remaining) // 2
    red_players = remaining[:midpoint]
    blue_players = remaining[midpoint:]

    if len(red_players) == 0 and blue_players:
        red_players.append(blue_players.pop(0))
    if len(blue_players) == 0 and red_players:
        blue_players.append(red_players.pop())

    for player_id in red_players:
        result[player_id] = "red_player"
    for player_id in blue_players:
        result[player_id] = "blue_player"

    return result

def validate_assignments(room):
    players = room["players"].values()
    assignments = [player.get("assignment", "spectator") for player in players]

    if assignments.count("red_spymaster") != 1:
        return False, "Need exactly 1 red spymaster"
    if assignments.count("blue_spymaster") != 1:
        return False, "Need exactly 1 blue spymaster"
    if assignments.count("red_player") < 1:
        return False, "Need at least 1 red player"
    if assignments.count("blue_player") < 1:
        return False, "Need at least 1 blue player"

    return True, ""

def count_remaining_agents(cards):
    red_remaining = sum(1 for card in cards if card["role"] == "red" and not card["revealed"])
    blue_remaining = sum(1 for card in cards if card["role"] == "blue" and not card["revealed"])
    return red_remaining, blue_remaining

def other_team(team):
    return "blue" if team == "red" else "red"

def assignment_team(assignment):
    if assignment.startswith("red_"):
        return "red"
    if assignment.startswith("blue_"):
        return "blue"
    return None

def assignment_is_spymaster(assignment):
    return assignment in {"red_spymaster", "blue_spymaster"}

def assignment_is_player(assignment):
    return assignment in {"red_player", "blue_player"}

def build_game(room):
    selected_words = random.sample(WORDS, 25)
    starting_team = random.choice(["red", "blue"])
    other = other_team(starting_team)

    roles = (
        [starting_team] * 9 +
        [other] * 8 +
        ["neutral"] * 7 +
        ["assassin"]
    )
    random.shuffle(roles)

    cards = [
        {"word": word, "role": roles[i], "revealed": False}
        for i, word in enumerate(selected_words)
    ]

    player_roles = {}
    for player in room["players"].values():
        player_roles[player["client_id"]] = player.get("assignment", "spectator")

    red_remaining, blue_remaining = count_remaining_agents(cards)

    return {
        "status": "in_game",
        "starting_team": starting_team,
        "turn": starting_team,
        "phase": "clue",
        "clue_word": "",
        "clue_number": 0,
        "guesses_made": 0,
        "guesses_allowed": 0,
        "winner": None,
        "game_over": False,
        "cards": cards,
        "player_roles": player_roles,
        "history": [],
        "red_remaining": red_remaining,
        "blue_remaining": blue_remaining
    }

def update_remaining_counts(game):
    red_remaining, blue_remaining = count_remaining_agents(game["cards"])
    game["red_remaining"] = red_remaining
    game["blue_remaining"] = blue_remaining

def check_winner_by_completion(game):
    if game["red_remaining"] == 0:
        game["winner"] = "red"
        game["game_over"] = True
    elif game["blue_remaining"] == 0:
        game["winner"] = "blue"
        game["game_over"] = True

def end_turn(game, reason="ended"):
    game["turn"] = other_team(game["turn"])
    game["phase"] = "clue"
    game["clue_word"] = ""
    game["clue_number"] = 0
    game["guesses_made"] = 0
    game["guesses_allowed"] = 0
    game["history"].append({
        "type": "turn_end",
        "reason": reason,
        "next_turn": game["turn"]
    })

def room_public_state(room_code):
    room = rooms[room_code]
    return {
        "code": room_code,
        "host_client_id": room["host_client_id"],
        "players": list(room["players"].values()),
        "status": room["status"]
    }

def make_common_game_state(room_code, client_id):
    room = rooms[room_code]
    game = room["game"]
    assignment = game["player_roles"].get(client_id, "spectator")
    return {
        "assignment": assignment,
        "room_code": room_code,
        "starting_team": game["starting_team"],
        "turn": game["turn"],
        "phase": game["phase"],
        "clue_word": game["clue_word"],
        "clue_number": game["clue_number"],
        "guesses_made": game["guesses_made"],
        "guesses_allowed": game["guesses_allowed"],
        "winner": game["winner"],
        "game_over": game["game_over"],
        "red_remaining": game["red_remaining"],
        "blue_remaining": game["blue_remaining"],
        "history": game["history"][-8:]
    }

def game_state_for_client(room_code, client_id):
    room = rooms[room_code]
    game = room["game"]
    if not game:
        return None

    assignment = game["player_roles"].get(client_id, "spectator")
    common = make_common_game_state(room_code, client_id)

    if assignment_is_spymaster(assignment):
        return {
            **common,
            "mode": "spymaster",
            "cards": [
                {
                    "word": card["word"],
                    "role": card["role"],
                    "revealed": card["revealed"]
                }
                for card in game["cards"]
            ]
        }

    return {
        **common,
        "mode": "player",
        "cards": [
            {
                "word": card["word"],
                "revealed": card["revealed"],
                "revealed_role": card["role"] if card["revealed"] else None
            }
            for card in game["cards"]
        ]
    }

def emit_room_state(room_code):
    socketio.emit("room_state", room_public_state(room_code), to=room_code)

def emit_game_state(room_code):
    for sid, client in list(sid_to_client.items()):
        if client["room_code"] != room_code:
            continue
        payload = game_state_for_client(room_code, client["client_id"])
        if payload:
            socketio.emit("game_state", payload, to=sid)

@app.route("/")
def landing():
    return render_template("landing.html")

@app.route("/room/<code>")
def room_page(code):
    code = code.upper()
    if code not in rooms:
        return redirect(url_for("landing"))
    return render_template("room.html", room_code=code)

@app.route("/game/<code>")
def game_page(code):
    code = code.upper()
    if code not in rooms:
        return redirect(url_for("landing"))
    return render_template("game.html", room_code=code)

@socketio.on("connect")
def handle_connect(auth):
    client_id = ""
    room_code = ""
    if auth and isinstance(auth, dict):
        client_id = str(auth.get("client_id", "")).strip()
        room_code = str(auth.get("room_code", "")).strip().upper()

    sid_to_client[request.sid] = {
        "client_id": client_id,
        "room_code": room_code
    }

    if room_code and room_code in rooms:
        join_room(room_code)
        emit_room_state(room_code)
        if rooms[room_code]["game"]:
            emit_game_state(room_code)

@socketio.on("disconnect")
def handle_disconnect():
    sid_to_client.pop(request.sid, None)

@socketio.on("create_room")
def handle_create_room(data):
    name = str(data.get("name", "")).strip()
    client_id = str(data.get("client_id", "")).strip()

    if not name or not client_id:
        emit("create_room_result", {"ok": False, "message": "Name is required"})
        return

    code = make_room_code()
    rooms[code] = {
        "host_client_id": client_id,
        "players": {
            client_id: {
                "client_id": client_id,
                "name": name,
                "assignment": "spectator"
            }
        },
        "status": "lobby",
        "game": None
    }

    emit("create_room_result", {"ok": True, "room_code": code})

@socketio.on("join_room_request")
def handle_join_room_request(data):
    name = str(data.get("name", "")).strip()
    client_id = str(data.get("client_id", "")).strip()
    room_code = str(data.get("room_code", "")).strip().upper()

    if not name or not client_id or not room_code:
        emit("join_room_result", {"ok": False, "message": "Missing name or room code"})
        return

    if room_code not in rooms:
        emit("join_room_result", {"ok": False, "message": "Room not found"})
        return

    rooms[room_code]["players"][client_id] = {
        "client_id": client_id,
        "name": name,
        "assignment": rooms[room_code]["players"].get(client_id, {}).get("assignment", "spectator")
    }

    emit("join_room_result", {"ok": True, "room_code": room_code})

@socketio.on("register_room_presence")
def handle_register_room_presence(data):
    client_id = str(data.get("client_id", "")).strip()
    room_code = str(data.get("room_code", "")).strip().upper()

    if room_code not in rooms:
        return

    sid_to_client[request.sid] = {
        "client_id": client_id,
        "room_code": room_code
    }

    join_room(room_code)
    emit_room_state(room_code)

    if rooms[room_code]["game"]:
        emit_game_state(room_code)

@socketio.on("shuffle_team_assignments")
def handle_shuffle_team_assignments(data):
    client_id = str(data.get("client_id", "")).strip()
    room_code = str(data.get("room_code", "")).strip().upper()

    if room_code not in rooms:
        return

    room = rooms[room_code]
    if room["host_client_id"] != client_id or room["status"] != "lobby":
        return

    assignments = shuffle_assignments(room["players"].keys())
    for player_id, assignment in assignments.items():
        room["players"][player_id]["assignment"] = assignment

    emit_room_state(room_code)

@socketio.on("set_player_assignment")
def handle_set_player_assignment(data):
    client_id = str(data.get("client_id", "")).strip()
    room_code = str(data.get("room_code", "")).strip().upper()
    target_client_id = str(data.get("target_client_id", "")).strip()
    assignment = str(data.get("assignment", "")).strip()

    if room_code not in rooms or assignment not in ASSIGNMENTS:
        return

    room = rooms[room_code]
    if room["host_client_id"] != client_id or room["status"] != "lobby":
        return
    if target_client_id not in room["players"]:
        return

    room["players"][target_client_id]["assignment"] = assignment
    emit_room_state(room_code)

@socketio.on("start_game")
def handle_start_game(data):
    client_id = str(data.get("client_id", "")).strip()
    room_code = str(data.get("room_code", "")).strip().upper()

    if room_code not in rooms:
        emit("start_game_result", {"ok": False, "message": "Room not found"})
        return

    room = rooms[room_code]
    if room["host_client_id"] != client_id:
        emit("start_game_result", {"ok": False, "message": "Only host can start"})
        return

    valid, message = validate_assignments(room)
    if not valid:
        emit("start_game_result", {"ok": False, "message": message})
        return

    room["status"] = "in_game"
    room["game"] = build_game(room)

    emit_room_state(room_code)
    socketio.emit("game_started", {"room_code": room_code}, to=room_code)
    emit_game_state(room_code)
    emit("start_game_result", {"ok": True})

@socketio.on("request_game_state")
def handle_request_game_state(data):
    client_id = str(data.get("client_id", "")).strip()
    room_code = str(data.get("room_code", "")).strip().upper()

    if room_code not in rooms:
        return

    payload = game_state_for_client(room_code, client_id)
    if payload:
        emit("game_state", payload)

@socketio.on("submit_clue")
def handle_submit_clue(data):
    client_id = str(data.get("client_id", "")).strip()
    room_code = str(data.get("room_code", "")).strip().upper()
    clue_word = str(data.get("clue_word", "")).strip()
    clue_number = data.get("clue_number")

    if room_code not in rooms:
        emit("action_error", {"message": "Room not found"})
        return

    room = rooms[room_code]
    game = room["game"]
    if not game or game["game_over"]:
        emit("action_error", {"message": "Game is not active"})
        return

    assignment = game["player_roles"].get(client_id, "spectator")
    required_assignment = f"{game['turn']}_spymaster"

    if assignment != required_assignment:
        emit("action_error", {"message": "Only current team's spymaster can submit the clue"})
        return

    if game["phase"] != "clue":
        emit("action_error", {"message": "Not clue phase"})
        return

    if not clue_word or " " in clue_word:
        emit("action_error", {"message": "Clue must be a single word"})
        return

    try:
        clue_number = int(clue_number)
    except (TypeError, ValueError):
        emit("action_error", {"message": "Clue number must be a number"})
        return

    if clue_number < 0:
        emit("action_error", {"message": "Clue number cannot be negative"})
        return

    game["clue_word"] = clue_word
    game["clue_number"] = clue_number
    game["guesses_made"] = 0
    game["guesses_allowed"] = clue_number + 1 if clue_number > 0 else 99
    game["phase"] = "guess"
    game["history"].append({
        "type": "clue",
        "team": game["turn"],
        "clue_word": clue_word,
        "clue_number": clue_number
    })

    emit_game_state(room_code)

@socketio.on("reveal_card")
def handle_reveal_card(data):
    client_id = str(data.get("client_id", "")).strip()
    room_code = str(data.get("room_code", "")).strip().upper()
    index = data.get("index")

    if room_code not in rooms:
        emit("action_error", {"message": "Room not found"})
        return
    if not isinstance(index, int):
        emit("action_error", {"message": "Invalid card"})
        return

    room = rooms[room_code]
    game = room["game"]
    if not game or game["game_over"]:
        emit("action_error", {"message": "Game is not active"})
        return

    assignment = game["player_roles"].get(client_id, "spectator")
    if not assignment_is_player(assignment):
        emit("action_error", {"message": "Only operatives can guess"})
        return

    if assignment_team(assignment) != game["turn"]:
        emit("action_error", {"message": "Not your team's turn"})
        return

    if game["phase"] != "guess":
        emit("action_error", {"message": "Wait for a clue first"})
        return

    if index < 0 or index >= len(game["cards"]):
        emit("action_error", {"message": "Invalid card"})
        return

    card = game["cards"][index]
    if card["revealed"]:
        emit("action_error", {"message": "Card already revealed"})
        return

    card["revealed"] = True
    game["guesses_made"] += 1

    revealed_role = card["role"]
    current_team = game["turn"]

    game["history"].append({
        "type": "guess",
        "team": current_team,
        "word": card["word"],
        "role": revealed_role
    })

    if revealed_role == "assassin":
        game["winner"] = other_team(current_team)
        game["game_over"] = True
        game["history"].append({
            "type": "game_over",
            "reason": "assassin",
            "winner": game["winner"]
        })
        emit_game_state(room_code)
        return

    update_remaining_counts(game)
    check_winner_by_completion(game)

    if game["game_over"]:
        game["history"].append({
            "type": "game_over",
            "reason": "all_agents_found",
            "winner": game["winner"]
        })
        emit_game_state(room_code)
        return

    if revealed_role != current_team:
        end_turn(game, reason="wrong_guess")
        emit_game_state(room_code)
        return

    if game["guesses_made"] >= game["guesses_allowed"]:
        end_turn(game, reason="guess_limit")
        emit_game_state(room_code)
        return

    emit_game_state(room_code)

@socketio.on("end_turn")
def handle_end_turn(data):
    client_id = str(data.get("client_id", "")).strip()
    room_code = str(data.get("room_code", "")).strip().upper()

    if room_code not in rooms:
        emit("action_error", {"message": "Room not found"})
        return

    room = rooms[room_code]
    game = room["game"]
    if not game or game["game_over"]:
        emit("action_error", {"message": "Game is not active"})
        return

    assignment = game["player_roles"].get(client_id, "spectator")
    if assignment_team(assignment) != game["turn"]:
        emit("action_error", {"message": "Not your team's turn"})
        return

    if game["phase"] != "guess":
        emit("action_error", {"message": "You can only end turn during guess phase"})
        return

    end_turn(game, reason="manual_end")
    emit_game_state(room_code)

if __name__ == "__main__":
    socketio.run(app, host="0.0.0.0", port=5555, debug=False)
