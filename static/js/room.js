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

const roomStatus = document.getElementById("roomStatus");
const hostName = document.getElementById("hostName");
const playerList = document.getElementById("playerList");
const startGameBtn = document.getElementById("startGameBtn");
const shuffleTeamsBtn = document.getElementById("shuffleTeamsBtn");
const roomMessage = document.getElementById("roomMessage");

const ASSIGNMENT_OPTIONS = [
    { value: "spectator", label: "Spectator" },
    { value: "red_spymaster", label: "Red spymaster" },
    { value: "red_player", label: "Red player" },
    { value: "blue_spymaster", label: "Blue spymaster" },
    { value: "blue_player", label: "Blue player" },
];

socket.on("connect", () => {
    socket.emit("register_room_presence", {
        client_id: clientId,
        room_code: roomCode,
    });
});

function createAssignmentSelect(player, isHost) {
    const select = document.createElement("select");
    select.className = "assignment-select";

    ASSIGNMENT_OPTIONS.forEach((optionData) => {
        const option = document.createElement("option");
        option.value = optionData.value;
        option.textContent = optionData.label;
        option.selected = player.assignment === optionData.value;
        select.appendChild(option);
    });

    select.disabled = !isHost;

    select.addEventListener("change", () => {
        socket.emit("set_player_assignment", {
            client_id: clientId,
            room_code: roomCode,
            target_client_id: player.client_id,
            assignment: select.value,
        });
    });

    return select;
}

socket.on("room_state", (state) => {
    roomStatus.textContent = state.status;

    const host = state.players.find(
        (player) => player.client_id === state.host_client_id,
    );
    hostName.textContent = host ? host.name : "-";

    const isHost = state.host_client_id === clientId;
    shuffleTeamsBtn.disabled = !isHost;
    startGameBtn.disabled = !isHost;

    playerList.innerHTML = "";

    state.players.forEach((player) => {
        const item = document.createElement("div");
        item.className = "list-item player-row";

        const left = document.createElement("div");
        left.className = "player-meta";
        left.textContent =
            player.client_id === state.host_client_id
                ? `${player.name} (host)`
                : player.name;

        const right = document.createElement("div");
        right.className = "player-controls";
        right.appendChild(createAssignmentSelect(player, isHost));

        item.appendChild(left);
        item.appendChild(right);
        playerList.appendChild(item);
    });

    if (state.status === "in_game") {
        window.location.href = `/game/${roomCode}`;
    }
});

socket.on("game_started", (payload) => {
    if (payload.room_code === roomCode) {
        window.location.href = `/game/${roomCode}`;
    }
});

socket.on("start_game_result", (result) => {
    roomMessage.textContent = result.ok
        ? "Starting game..."
        : result.message || "Unable to start game";
});

shuffleTeamsBtn.addEventListener("click", () => {
    socket.emit("shuffle_team_assignments", {
        client_id: clientId,
        room_code: roomCode,
    });
    roomMessage.textContent = "Teams shuffled.";
});

startGameBtn.addEventListener("click", () => {
    socket.emit("start_game", {
        client_id: clientId,
        room_code: roomCode,
    });
});
