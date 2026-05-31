function getClientId() {
    let clientId = sessionStorage.getItem("client_id");
    if (!clientId) {
        clientId = "client-" + Math.random().toString(36).slice(2) + Date.now();
        sessionStorage.setItem("client_id", clientId);
    }
    return clientId;
}

const clientId = getClientId();
const socket = io({ auth: { client_id: clientId, room_code: "" } });

const nameInput = document.getElementById("nameInput");
const roomCodeInput = document.getElementById("roomCodeInput");
const createRoomBtn = document.getElementById("createRoomBtn");
const joinRoomBtn = document.getElementById("joinRoomBtn");
const landingError = document.getElementById("landingError");

function saveName() {
    sessionStorage.setItem("player_name", nameInput.value.trim());
}

function loadName() {
    nameInput.value = sessionStorage.getItem("player_name") || "";
}

createRoomBtn.addEventListener("click", () => {
    const name = nameInput.value.trim();
    saveName();
    socket.emit("create_room", { name, client_id: clientId });
});

joinRoomBtn.addEventListener("click", () => {
    const name = nameInput.value.trim();
    const roomCode = roomCodeInput.value.trim().toUpperCase();
    saveName();
    socket.emit("join_room_request", {
        name,
        client_id: clientId,
        room_code: roomCode,
    });
});

socket.on("create_room_result", (result) => {
    if (result.ok) {
        window.location.href = `/room/${result.room_code}`;
    } else {
        landingError.textContent = result.message || "Unable to create room";
    }
});

socket.on("join_room_result", (result) => {
    if (result.ok) {
        window.location.href = `/room/${result.room_code}`;
    } else {
        landingError.textContent = result.message || "Unable to join room";
    }
});

loadName();
