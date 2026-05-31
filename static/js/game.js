function getClientId() {
    let clientId = sessionStorage.getItem("client_id");
    if (!clientId) {
        clientId = "client-" + Math.random().toString(36).slice(2) + Date.now();
        sessionStorage.setItem("client_id", clientId);
    }
    return clientId;
}

const clientId = getClientId();
const roomCode = window.ROOM_CODE;
const socket = io({ auth: { client_id: clientId, room_code: roomCode } });

const board = document.getElementById("board");
const modeLabel = document.getElementById("modeLabel");
const assignmentLabel = document.getElementById("assignmentLabel");
const turnEl = document.getElementById("turn");
const phaseLabel = document.getElementById("phaseLabel");
const statusBanner = document.getElementById("statusBanner");
const actionError = document.getElementById("actionError");
const cluePanel = document.getElementById("cluePanel");
const guessPanel = document.getElementById("guessPanel");
const clueWordInput = document.getElementById("clueWordInput");
const clueNumberInput = document.getElementById("clueNumberInput");
const submitClueBtn = document.getElementById("submitClueBtn");
const endTurnBtn = document.getElementById("endTurnBtn");
const clueDisplay = document.getElementById("clueDisplay");
const guessCount = document.getElementById("guessCount");

function roleClass(role) {
    if (!role) return "is-hidden";
    return `is-${role}`;
}

function formatAssignment(assignment) {
    const map = {
        spectator: "Spectator",
        red_spymaster: "Red spymaster",
        red_player: "Red player",
        blue_spymaster: "Blue spymaster",
        blue_player: "Blue player",
    };
    return map[assignment] || "-";
}

function isSpymaster(assignment) {
    return assignment === "red_spymaster" || assignment === "blue_spymaster";
}

function isOperative(assignment) {
    return assignment === "red_player" || assignment === "blue_player";
}

function assignmentTeam(assignment) {
    if (!assignment) return null;
    if (assignment.startsWith("red_")) return "red";
    if (assignment.startsWith("blue_")) return "blue";
    return null;
}

function renderBoard(state) {
    board.innerHTML = "";

    const cards = state.cards || [];
    const canClick =
        !state.game_over &&
        state.phase === "guess" &&
        isOperative(state.assignment) &&
        assignmentTeam(state.assignment) === state.turn;

    cards.forEach((card, index) => {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "card";

        if (state.mode === "spymaster") {
            button.classList.add(roleClass(card.role));
            button.innerHTML = `<span class="card-word">${card.word}</span><small>${card.role}</small>`;
            if (card.revealed) {
                button.classList.add("is-revealed-spy");
                button.insertAdjacentHTML(
                    "beforeend",
                    `<span class="revealed-badge">✓</span>`,
                );
            }
        } else {
            button.classList.add(roleClass(card.revealed_role));
            button.textContent = card.word;
            if (card.revealed) {
                button.classList.add("is-revealed");
            }
        }

        if (card.revealed || !canClick) {
            button.disabled = true;
        } else {
            button.addEventListener("click", () => {
                socket.emit("reveal_card", {
                    client_id: clientId,
                    room_code: roomCode,
                    index: index,
                });
            });
        }

        board.appendChild(button);
    });
}

function renderState(state) {
    assignmentLabel.textContent = formatAssignment(state.assignment);
    modeLabel.textContent = state.mode || "-";
    turnEl.textContent = state.turn || "-";
    phaseLabel.textContent = state.phase || "-";
    clueDisplay.textContent = state.clue_word
        ? `${state.clue_word} : ${state.clue_number}`
        : "-";
    guessCount.textContent = `${state.guesses_made || 0} / ${state.guesses_allowed || 0}`;

    if (state.game_over) {
        statusBanner.textContent = `Game over. Winner: ${state.winner || "-"}`;
    } else if (state.phase === "clue") {
        statusBanner.textContent = `${state.turn || "-"} spymaster gives a clue.`;
    } else {
        statusBanner.textContent = `${state.turn || "-"} team is guessing.`;
    }

    const myTeam = assignmentTeam(state.assignment);
    const myTurn = myTeam && myTeam === state.turn;

    cluePanel.classList.toggle(
        "hidden",
        !(
            state.phase === "clue" &&
            isSpymaster(state.assignment) &&
            myTurn &&
            !state.game_over
        ),
    );

    guessPanel.classList.toggle(
        "hidden",
        !(state.phase === "guess" && myTurn && !state.game_over),
    );

    renderBoard(state);
}

socket.on("connect", () => {
    statusBanner.textContent = "Connected. Loading board...";
    socket.emit("register_room_presence", {
        client_id: clientId,
        room_code: roomCode,
    });
    socket.emit("request_game_state", {
        client_id: clientId,
        room_code: roomCode,
    });
});

socket.on("game_state", (state) => {
    actionError.textContent = "";
    renderState(state);
});

socket.on("action_error", (payload) => {
    actionError.textContent = payload.message || "Action failed";
});

submitClueBtn.addEventListener("click", () => {
    socket.emit("submit_clue", {
        client_id: clientId,
        room_code: roomCode,
        clue_word: clueWordInput.value.trim(),
        clue_number: clueNumberInput.value,
    });
});

endTurnBtn.addEventListener("click", () => {
    socket.emit("end_turn", {
        client_id: clientId,
        room_code: roomCode,
    });
});
