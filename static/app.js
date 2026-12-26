const $ = id => document.getElementById(id);
let ws, mic, inCtx, outCtx, playAt = 0, sources = [], bubble, done;

const status = t => $("status").textContent = t;
const el = (tag, text, cls) => Object.assign(document.createElement(tag), { textContent: text ?? "", className: cls || "" });

const worklet = `registerProcessor("pcm", class extends AudioWorkletProcessor {
  buf = [];
  process([[ch]]) {
    if (ch) this.buf.push(...ch);
    if (this.buf.length >= 1600) {
      const pcm = Int16Array.from(this.buf.splice(0), s => Math.max(-1, Math.min(1, s)) * 32767);
      this.port.postMessage(pcm, [pcm.buffer]);
    }
    return true;
  }
});`;

$("start").onclick = async () => {
  $("start").disabled = true;
  done = false; bubble = null;
  $("log").replaceChildren(); $("result").replaceChildren(); $("result").hidden = true;
  $("heading").textContent = "Conversation";
  try {
    mic = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    inCtx = new AudioContext({ sampleRate: 16000 });
    outCtx = new AudioContext({ sampleRate: 24000 });
    await inCtx.audioWorklet.addModule(URL.createObjectURL(new Blob([worklet], { type: "text/javascript" })));
  } catch (e) {
    stopAudio();
    return finish("Microphone unavailable. Allow access in your browser, then start again.");
  }
  status("Connecting…");
  ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws?code=${encodeURIComponent($("code").value)}`);
  ws.onmessage = e => handle(JSON.parse(e.data));
  ws.onclose = () => { if (!done) { stopAudio(); finish("Connection lost. Start again."); } };
};

function capture() {
  const node = new AudioWorkletNode(inCtx, "pcm");
  node.port.onmessage = ({ data }) => {
    if (ws.readyState !== 1) return;
    ws.send(JSON.stringify({ type: "audio", data: btoa(String.fromCharCode(...new Uint8Array(data.buffer))) }));
    const level = Math.min(1, Math.sqrt(data.reduce((a, s) => a + s * s, 0) / data.length) / 4000);
    $("orb").style.setProperty("--level", level);
  };
  inCtx.createMediaStreamSource(mic).connect(node);
  node.connect(inCtx.destination); // silent output; keeps the processor running
  inCtx.resume(); // in case the browser left the microphone context paused
}

function play(b64) {
  const pcm = new Int16Array(Uint8Array.from(atob(b64), c => c.charCodeAt(0)).buffer);
  const buf = outCtx.createBuffer(1, pcm.length, 24000);
  buf.getChannelData(0).set(Float32Array.from(pcm, s => s / 32768));
  const src = outCtx.createBufferSource();
  src.buffer = buf; src.connect(outCtx.destination);
  playAt = Math.max(playAt, outCtx.currentTime);
  src.start(playAt); playAt += buf.duration;
  sources.push(src); $("orb").classList.add("speaking");
  src.onended = () => { sources = sources.filter(s => s !== src); if (!sources.length) $("orb").classList.remove("speaking"); };
}
const hush = () => { sources.forEach(s => s.stop()); playAt = 0; };

function stopAudio() {
  mic?.getTracks().forEach(t => t.stop());
  inCtx?.close(); hush(); outCtx?.close();
  mic = inCtx = outCtx = null; sources = [];
  $("orb").classList.remove("speaking"); $("orb").style.setProperty("--level", 0);
}

function finish(message) {
  done = true; status(message);
  $("start").disabled = false; $("start").hidden = false; $("start").textContent = "Start again";
  $("end").hidden = $("help").hidden = true;
}

function handle(m) {
  if (m.type === "ready") {
    capture(); status("Listening. Say hello to Margaret.");
    $("start").hidden = true; $("end").hidden = $("help").hidden = false; $("end").disabled = false;
  } else if (m.type === "audio" && mic) play(m.data);
  else if (m.type === "interrupted") hush();
  else if (m.type === "turn") bubble = null;
  else if (m.type === "warn") status(m.text);
  else if (m.type === "text") {
    if (bubble?.dataset.who !== m.who) {
      bubble = el("div", "", "msg " + m.who); bubble.dataset.who = m.who;
      bubble.append(el("b", m.who === "Student" ? "You" : "Margaret"), el("span"));
      $("log").append(bubble);
    }
    bubble.lastChild.textContent += m.text;
    bubble.scrollIntoView({ block: "nearest" });
  } else if (m.type === "help") {
    stopAudio(); finish("The role-play has stopped.");
    show("Let’s pause here", [el("p", "You don’t need to carry on, and you have done nothing wrong. Please speak to " + m.trainer + "."),
      el("p", "If you are in immediate danger, call your local emergency number (112 in India).")]);
    $("log").replaceChildren();
  } else if (m.type === "feedback") {
    stopAudio(); finish("Session complete.");
    const cards = ["communication", "consent", "dignity"].map(k => {
      const a = m.data[k], card = el("div", "", "area"), h = el("h3");
      h.append(el("span", k[0].toUpperCase() + k.slice(1)), el("span", a.score + " of 5"));
      card.append(h, Object.assign(el("meter"), { min: 0, max: 5, value: a.score }),
        el("p", "What worked: " + a.did_well), el("p", "Try next: " + a.try_next));
      return card;
    });
    show("Your feedback", [el("p", m.data.summary), ...cards,
      el("small", `AI-generated practice feedback, not a formal assessment. Live voice cost estimate: $${m.usage.live_usd.toFixed(3)}; text model tokens: ${m.usage.text_tokens}.`)]);
  } else if (m.type === "error") { stopAudio(); finish(m.text); }
}

function show(title, nodes) {
  $("heading").textContent = title;
  $("result").hidden = false; $("result").replaceChildren(...nodes);
  document.querySelector(".panel").scrollTop = 0;
}

$("end").onclick = () => {
  $("end").disabled = true; status("Preparing your feedback…"); stopAudio();
  ws.send(JSON.stringify({ type: "end" }));
};
$("help").onclick = () => { stopAudio(); ws.send(JSON.stringify({ type: "help" })); };
