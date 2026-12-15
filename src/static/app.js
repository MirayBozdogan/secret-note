const $ = (id) => document.getElementById(id);
const IV_BYTES = 12;

function toBase64Url(bytes) {
  const binary = Array.from(bytes, (byte) => String.fromCharCode(byte)).join("");
  return btoa(binary).replaceAll("+", "-").replaceAll("/", "_").replaceAll("=", "");
}

function fromBase64Url(text) {
  const binary = atob(text.replaceAll("-", "+").replaceAll("_", "/"));
  return Uint8Array.from(binary, (char) => char.charCodeAt(0));
}

async function encrypt(text) {
  const key = crypto.getRandomValues(new Uint8Array(32));
  const iv = crypto.getRandomValues(new Uint8Array(IV_BYTES));
  const aes = await crypto.subtle.importKey("raw", key, "AES-GCM", false, ["encrypt"]);
  const data = new TextEncoder().encode(text);
  const encrypted = new Uint8Array(await crypto.subtle.encrypt({ name: "AES-GCM", iv }, aes, data));
  return { key: toBase64Url(key), ciphertext: toBase64Url([...iv, ...encrypted]) };
}

async function decrypt(ciphertext, key) {
  const bytes = fromBase64Url(ciphertext);
  const iv = bytes.slice(0, IV_BYTES);
  const aes = await crypto.subtle.importKey("raw", fromBase64Url(key), "AES-GCM", false, ["decrypt"]);
  const data = await crypto.subtle.decrypt({ name: "AES-GCM", iv }, aes, bytes.slice(IV_BYTES));
  return new TextDecoder().decode(data);
}

async function post(path, body) {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error ?? "Something went wrong. Please try again.");
  return data;
}

function show(id) {
  for (const view of ["write", "share", "read", "opened"]) $(view).hidden = view !== id;
  $("message").textContent = "";
}

// Runs an action with its button disabled, so a double click cannot send it twice.
async function run(button, action) {
  button.disabled = true;
  try {
    await action();
  } catch (error) {
    $("message").textContent = error.message || "The note could not be decrypted.";
  } finally {
    button.disabled = false;
  }
}

function start() {
  const hash = location.hash.slice(1);
  if (!hash) return show("write");
  if (/^[\w-]{22}\.[\w-]{43}$/.test(hash)) return show("read");
  show(null);
  $("message").textContent = "This link is incomplete. Ask the sender to copy it again.";
}

$("write").addEventListener("submit", (event) => {
  event.preventDefault();
  run(event.submitter, async () => {
    const { key, ciphertext } = await encrypt($("text").value);
    const { id } = await post("/notes", { ciphertext, lifetime: $("lifetime").value });
    // Browsers never send the part after "#" to the server, so the key stays with the reader.
    $("link").value = `${location.origin}/#${id}.${key}`;
    $("text").value = "";
    show("share");
  });
});

$("copy").addEventListener("click", () =>
  run($("copy"), async () => {
    await navigator.clipboard.writeText($("link").value);
    $("message").textContent = "Copied.";
  }),
);

$("open").addEventListener("click", () =>
  run($("open"), async () => {
    const [id, key] = location.hash.slice(1).split(".");
    const { ciphertext } = await post(`/notes/${id}/open`, {});
    $("note").textContent = await decrypt(ciphertext, key);
    show("opened");
    history.replaceState(null, "", "/");
  }),
);

window.addEventListener("hashchange", start);
start();
