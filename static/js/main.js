/**
 * CyberTutor OS — main.js
 * ─────────────────────────────────────────────────────────────────────────
 * Responsibilities:
 *   1. Initialise and configure the Xterm.js terminal
 *   2. Handle all user input (typing, backspace, enter)
 *   3. Send commands to the Flask backend via Fetch API
 *   4. Receive JSON responses and update the terminal + AI Mentor panel
 *   5. Manage the gamification UI (level, score, progress bar, history)
 *
 * [AI INTEGRATION POINT] — Search this file for that comment tag to see
 * exactly where streaming AI responses would be rendered.
 * ─────────────────────────────────────────────────────────────────────────
 */

// ─────────────────────────────────────────────────────────────────────────
// XTERM.JS SETUP
// ─────────────────────────────────────────────────────────────────────────

const term = new Terminal({
  cursorBlink: true,
  cursorStyle: 'block',
  theme: {
    background:     '#0a0b0f',
    foreground:     '#e8ecf0',
    cursor:         '#00d4ff',
    cursorAccent:   '#000000',
    selectionBackground: 'rgba(0, 212, 255, 0.2)',
    // ANSI colours matching Kali's terminal palette
    black:          '#0d0e13',
    red:            '#ff3c5c',
    green:          '#39ff14',
    yellow:         '#ffaa00',
    blue:           '#00d4ff',
    magenta:        '#c678dd',
    cyan:           '#56b6c2',
    white:          '#e8ecf0',
    brightBlack:    '#4a5261',
    brightRed:      '#ff5f7a',
    brightGreen:    '#5aff35',
    brightYellow:   '#ffcc44',
    brightBlue:     '#33ddff',
    brightMagenta:  '#d99fe8',
    brightCyan:     '#7acfd6',
    brightWhite:    '#ffffff',
  },
  fontFamily: '"JetBrains Mono", "Share Tech Mono", "Courier New", monospace',
  fontSize: 13,
  lineHeight: 1.4,
  letterSpacing: 0.3,
  scrollback: 2000,
  convertEol: true,
  allowTransparency: true,
});

const fitAddon = new FitAddon.FitAddon();
term.loadAddon(fitAddon);

// ─────────────────────────────────────────────────────────────────────────
// STATE
// ─────────────────────────────────────────────────────────────────────────

const state = {
  inputBuffer:   '',    // characters typed on current line
  history:       [],    // command history for ↑↓ navigation
  historyIndex:  -1,    // current position in history
  isProcessing:  false, // lock while waiting for server response
  level:         1,
  score:         0,
  totalCmds:     0,
  commandLog:    [],    // for the History tab
};

const PROMPT = '\r\n\x1b[1;32mroot\x1b[0m@\x1b[1;34mkali\x1b[0m:\x1b[1;33m~\x1b[0m\x1b[1;37m# \x1b[0m';

// ─────────────────────────────────────────────────────────────────────────
// BOOT SEQUENCE  →  Initialise terminal after the CSS animation plays
// ─────────────────────────────────────────────────────────────────────────

window.addEventListener('load', async () => {
  // Mount Xterm into the DOM
  const container = document.getElementById('terminal-container');
  term.open(container);
  fitAddon.fit();

  // Start the clock
  startClock();

  // Fetch session state from server
  let serverState;
  try {
    const res = await fetch('/state');
    serverState = await res.json();
  } catch (e) {
    serverState = { level: 1, score: 0, commands_run: 0, mission: '', completed: false };
  }

  // Sync local state
  state.level = serverState.level;
  state.score = serverState.score;
  state.totalCmds = serverState.commands_run;

  // Update UI panels
  updateLevelUI(serverState.level, serverState.score);
  updateProgress(serverState.level);
  renderMissionText(serverState.mission);
  document.getElementById('cmd-count').textContent = `${state.totalCmds} cmds`;

  // Wait for boot animation, then reveal terminal
  setTimeout(() => {
    const loadingEl = document.getElementById('term-loading');
    loadingEl.classList.add('fade-out');

    setTimeout(() => {
      loadingEl.style.display = 'none';

      // Print welcome banner
      printBanner();
      printWelcomeMessage(serverState.level, serverState.mission);
      term.write(PROMPT);
      term.focus();
    }, 500);
  }, 2600);

  // Resize terminal when window resizes
  window.addEventListener('resize', () => fitAddon.fit());
});

// ─────────────────────────────────────────────────────────────────────────
// BANNER & WELCOME
// ─────────────────────────────────────────────────────────────────────────

function printBanner() {
  const lines = [
    '\x1b[1;36m',
    '  ██████╗██╗   ██╗██████╗ ███████╗██████╗ ████████╗██╗   ██╗████████╗ ██████╗ ██████╗ ',
    ' ██╔════╝╚██╗ ██╔╝██╔══██╗██╔════╝██╔══██╗╚══██╔══╝██║   ██║╚══██╔══╝██╔═══██╗██╔══██╗',
    ' ██║      ╚████╔╝ ██████╔╝█████╗  ██████╔╝   ██║   ██║   ██║   ██║   ██║   ██║██████╔╝',
    ' ██║       ╚██╔╝  ██╔══██╗██╔══╝  ██╔══██╗   ██║   ██║   ██║   ██║   ██║   ██║██╔══██╗',
    ' ╚██████╗   ██║   ██████╔╝███████╗██║  ██║   ██║   ╚██████╔╝   ██║   ╚██████╔╝██║  ██║',
    '  ╚═════╝   ╚═╝   ╚═════╝ ╚══════╝╚═╝  ╚═╝   ╚═╝    ╚═════╝    ╚═╝    ╚═════╝ ╚═╝  ╚═╝',
    '\x1b[0m',
    '\x1b[1;32m                       ██████╗ ███████╗',
    '                       ██╔═══██╗██╔════╝',
    '                       ██║   ██║███████╗',
    '                       ██║   ██║╚════██║',
    '                       ╚██████╔╝███████║',
    '                        ╚═════╝ ╚══════╝\x1b[0m',
    '',
    '\x1b[1;36m━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\x1b[0m',
    `\x1b[0;37m  CyberTutor OS v1.0  |  Powered by ARIA AI Mentor  |  ${new Date().toUTCString()}\x1b[0m`,
    '\x1b[1;36m━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\x1b[0m',
    '\x1b[0;33m  ⚠  SIMULATED ENVIRONMENT — No real commands are executed on this system.\x1b[0m',
    '\x1b[0;33m  ⚠  For educational purposes only. Do NOT replicate against live systems.\x1b[0m',
    '\x1b[1;36m━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\x1b[0m',
  ];
  term.writeln(lines.join('\r\n'));
}

function printWelcomeMessage(level, mission) {
  term.writeln('\x1b[1;36mARIA:\x1b[0m \x1b[0;37mSecure connection established. Welcome, operative.\x1b[0m');
  term.writeln(`\x1b[1;36mARIA:\x1b[0m \x1b[0;37mYou are currently on \x1b[1;33mLevel ${level}\x1b[0m\x1b[0;37m. Check the mission panel on the right.\x1b[0m`);
  term.writeln('\x1b[0;37mType \x1b[1;32mhelp\x1b[0m\x1b[0;37m for available commands.\x1b[0m');
}

// ─────────────────────────────────────────────────────────────────────────
// INPUT HANDLING
// ─────────────────────────────────────────────────────────────────────────

term.onKey(({ key, domEvent }) => {
  if (state.isProcessing) return;

  const code = domEvent.keyCode;

  // ── ENTER ─────────────────────────────────────────────────────────────
  if (code === 13) {
    const cmd = state.inputBuffer.trim();
    state.inputBuffer = '';
    state.historyIndex = -1;
    term.write('\r\n');

    if (cmd.length === 0) {
      term.write(PROMPT);
      return;
    }

    // Add to history (dedup head)
    if (state.history[0] !== cmd) state.history.unshift(cmd);
    if (state.history.length > 100) state.history.pop();

    submitCommand(cmd);
    return;
  }

  // ── BACKSPACE ─────────────────────────────────────────────────────────
  if (code === 8) {
    if (state.inputBuffer.length > 0) {
      state.inputBuffer = state.inputBuffer.slice(0, -1);
      // Move cursor back, erase character, move cursor back again
      term.write('\b \b');
    }
    return;
  }

  // ── ARROW UP (history back) ──────────────────────────────────────────
  if (code === 38) {
    if (state.history.length === 0) return;
    state.historyIndex = Math.min(state.historyIndex + 1, state.history.length - 1);
    replaceCurrentInput(state.history[state.historyIndex]);
    return;
  }

  // ── ARROW DOWN (history forward) ─────────────────────────────────────
  if (code === 40) {
    if (state.historyIndex <= 0) {
      state.historyIndex = -1;
      replaceCurrentInput('');
      return;
    }
    state.historyIndex--;
    replaceCurrentInput(state.history[state.historyIndex]);
    return;
  }

  // ── CTRL+C (interrupt) ────────────────────────────────────────────────
  if (domEvent.ctrlKey && domEvent.key === 'c') {
    term.write('^C');
    state.inputBuffer = '';
    state.historyIndex = -1;
    term.write(PROMPT);
    return;
  }

  // ── CTRL+L (clear) ────────────────────────────────────────────────────
  if (domEvent.ctrlKey && domEvent.key === 'l') {
    term.clear();
    state.inputBuffer = '';
    term.write(PROMPT);
    return;
  }

  // ── Printable characters ──────────────────────────────────────────────
  if (key.length === 1 && !domEvent.ctrlKey && !domEvent.altKey && !domEvent.metaKey) {
    state.inputBuffer += key;
    term.write(key);
  }
});

/** Replace what's currently typed on the line with newText */
function replaceCurrentInput(newText) {
  // Erase current buffer on screen
  term.write('\b \b'.repeat(state.inputBuffer.length));
  // Actually erase using ANSI: move to column after prompt, clear to end
  // Simpler approach: write \r then rewrite the prompt + newText
  const promptLen = 'root@kali:~# '.length;
  term.write(`\r\x1b[${promptLen}C`);   // go to end of prompt
  term.write('\x1b[K');                   // clear rest of line
  term.write(newText);
  state.inputBuffer = newText;
}

// ─────────────────────────────────────────────────────────────────────────
// COMMAND SUBMISSION
// ─────────────────────────────────────────────────────────────────────────

async function submitCommand(cmd) {
  state.isProcessing = true;

  // Show a brief "thinking" spinner in the terminal
  const spinChars = ['⠋','⠙','⠹','⠸','⠼','⠴','⠦','⠧','⠇','⠏'];
  let spinIdx = 0;
  let spinInterval = setInterval(() => {
    term.write(`\r\x1b[2K\x1b[1;36m${spinChars[spinIdx % spinChars.length]}\x1b[0m`);
    spinIdx++;
  }, 80);

  // Show typing indicator in mentor panel
  showTypingIndicator();

  let data;
  try {
    const res = await fetch('/execute', {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body:    JSON.stringify({ command: cmd }),
    });

    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    data = await res.json();
  } catch (err) {
    clearInterval(spinInterval);
    term.write('\r\x1b[2K');
    term.writeln('\x1b[1;31m[ERROR]\x1b[0m Could not reach the backend server.');
    term.writeln('\x1b[0;33mMake sure Flask is running on port 5000.\x1b[0m');
    term.write(PROMPT);
    state.isProcessing = false;
    hideTypingIndicator();
    return;
  }

  clearInterval(spinInterval);
  term.write('\r\x1b[2K');   // clear spinner line

  // ── Render terminal output ─────────────────────────────────────────────
  if (data.terminal_output === '\033[CLEAR]') {
    term.clear();
  } else if (data.terminal_output && data.terminal_output.length > 0) {
    // Convert \n to \r\n for correct terminal rendering
    const output = data.terminal_output
      .replace(/\\033/g, '\x1b')   // normalise any escaped ESC sequences
      .replace(/\n/g, '\r\n');
    term.writeln(output);
  }

  // ── Update game state ──────────────────────────────────────────────────
  state.level    = data.level;
  state.score    = data.score;
  state.totalCmds++;

  // ── Update UI ─────────────────────────────────────────────────────────
  updateLevelUI(data.level, data.score);
  document.getElementById('cmd-count').textContent = `${state.totalCmds} cmds`;

  if (data.level_up) {
    updateProgress(data.level);
    flashTerminalSuccess();
    printLevelUpBanner(data.level - 1);
  }

  // Add to command history log
  addToHistoryLog(cmd, data.is_correct);

  // Update AI Mentor panel (slight delay so UI feels responsive)
  hideTypingIndicator();

  setTimeout(() => {
    updateMentorPanel(data);
  }, 150);

  term.write(PROMPT);
  state.isProcessing = false;

  // ── Check for tutorial completion ──────────────────────────────────────
  if (data.level > 3 && data.is_correct) {
    setTimeout(() => {
      showCompletionModal(data.score, state.totalCmds);
    }, 1200);
  }
}

// ─────────────────────────────────────────────────────────────────────────
// TERMINAL HELPERS
// ─────────────────────────────────────────────────────────────────────────

function printLevelUpBanner(completedLevel) {
  term.writeln('');
  term.writeln('\x1b[1;33m┌──────────────────────────────────────────────┐\x1b[0m');
  term.writeln(`\x1b[1;33m│\x1b[0m  \x1b[1;32m✔  MISSION ${completedLevel} COMPLETE\x1b[0m                         \x1b[1;33m│\x1b[0m`);
  term.writeln(`\x1b[1;33m│\x1b[0m  \x1b[1;36mLevel ${state.level} unlocked. Check your mission panel.\x1b[0m   \x1b[1;33m│\x1b[0m`);
  term.writeln('\x1b[1;33m└──────────────────────────────────────────────┘\x1b[0m');
  term.writeln('');
}

function flashTerminalSuccess() {
  const panel = document.getElementById('terminal-panel');
  panel.classList.add('flash-success');
  setTimeout(() => panel.classList.remove('flash-success'), 450);
}

// ─────────────────────────────────────────────────────────────────────────
// MENTOR PANEL UPDATES
// ─────────────────────────────────────────────────────────────────────────

/**
 * Main function to refresh the AI Mentor side panel.
 *
 * [AI INTEGRATION POINT] ──────────────────────────────────────────────────
 * For real LLM streaming, you'd:
 *   1. Open a fetch() call with a streaming response
 *   2. Read chunks via response.body.getReader()
 *   3. Append each text chunk to the dialogue bubble in real-time
 *      (instead of the one-shot update below)
 *
 * Example sketch:
 *   const reader = response.body.getReader();
 *   const decoder = new TextDecoder();
 *   let fullText = '';
 *   while (true) {
 *     const { done, value } = await reader.read();
 *     if (done) break;
 *     fullText += decoder.decode(value);
 *     document.getElementById('ai-dialogue-text').innerHTML = renderMarkdown(fullText);
 *   }
 * ─────────────────────────────────────────────────────────────────────────
 */
function updateMentorPanel(data) {
  // Update dialogue bubble
  if (data.ai_dialogue) {
    setDialogue(data.ai_dialogue);
  }

  // Update mission text
  if (data.next_mission) {
    renderMissionText(data.next_mission);
  }

  // Show/hide hint
  if (!data.is_correct && data.ai_dialogue) {
    showHint(data.ai_dialogue);
  } else {
    closeHint();
  }
}

function setDialogue(text) {
  const el = document.getElementById('ai-dialogue-text');
  el.innerHTML = renderMarkdown(text);

  const timeEl = document.getElementById('dialogue-time');
  timeEl.textContent = 'Just now';

  // Animate bubble
  const bubble = document.getElementById('ai-dialogue-bubble');
  bubble.style.animation = 'none';
  requestAnimationFrame(() => {
    bubble.style.animation = '';
    bubble.style.animationName = 'slideIn';
    bubble.style.animationDuration = '0.2s';
  });
}

function renderMissionText(text) {
  const el = document.getElementById('mission-text');
  el.innerHTML = renderMarkdown(text);
}

/**
 * Ultra-lightweight Markdown renderer.
 * Handles: **bold**, `code`, \n
 */
function renderMarkdown(text) {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\n/g, '<br>');
}

function showHint(text) {
  const hintBox = document.getElementById('hint-box');
  const hintText = document.getElementById('hint-text');
  hintText.innerHTML = renderMarkdown(text);
  hintBox.classList.remove('hidden');
}

function closeHint() {
  document.getElementById('hint-box').classList.add('hidden');
}

function showTypingIndicator() {
  const el = document.getElementById('ai-dialogue-text');
  el.innerHTML = '<div class="typing-indicator"><span></span><span></span><span></span></div>';
}

function hideTypingIndicator() {
  // Will be replaced by actual content in updateMentorPanel
}

// ─────────────────────────────────────────────────────────────────────────
// LEVEL & PROGRESS UI
// ─────────────────────────────────────────────────────────────────────────


function updateLevelUI(level, score) {
  document.getElementById('level-display').textContent = Math.min(level, 3);
  document.getElementById('score-display').textContent = score;

  // Animate score counter
  animateNumber('score-display', score);

  // Level badge on mission card
  document.getElementById('mission-level-badge').textContent = `LVL ${Math.min(level, 3)}`;
}

function updateProgress(level) {
  const totalLevels = 3;
  const completed = Math.min(level - 1, totalLevels);
  const pct = Math.round((completed / totalLevels) * 100);

  document.getElementById('progress-pct').textContent = `${pct}%`;
  document.getElementById('progress-fill').style.width = `${pct}%`;
  document.getElementById('progress-glow').style.left = `${pct}%`;

  // Update level dots
  document.querySelectorAll('.level-dot').forEach(dot => {
    const dotLevel = parseInt(dot.dataset.level);
    dot.classList.remove('active', 'completed');
    if (dotLevel < level) dot.classList.add('completed');
    else if (dotLevel === level) dot.classList.add('active');
  });
}

function animateNumber(elId, target) {
  const el = document.getElementById(elId);
  const start = parseInt(el.textContent) || 0;
  if (start === target) return;
  const step = (target - start) / 20;
  let current = start;
  const interval = setInterval(() => {
    current += step;
    if ((step > 0 && current >= target) || (step < 0 && current <= target)) {
      el.textContent = target;
      clearInterval(interval);
    } else {
      el.textContent = Math.round(current);
    }
  }, 16);
}

// ─────────────────────────────────────────────────────────────────────────
// HISTORY LOG
// ─────────────────────────────────────────────────────────────────────────

function addToHistoryLog(cmd, isCorrect) {
  state.commandLog.unshift({ cmd, correct: isCorrect, time: new Date() });

  const list = document.getElementById('history-list');
  const empty = list.querySelector('.history-empty');
  if (empty) empty.remove();

  const item = document.createElement('div');
  item.className = `history-item ${isCorrect ? 'correct' : 'incorrect'}`;
  item.innerHTML = `
    <span class="history-cmd">$ ${escapeHtml(cmd)}</span>
    <span class="history-status">${isCorrect ? '✓' : '✗'}</span>
  `;

  list.insertBefore(item, list.firstChild);

  // Keep history list tidy
  while (list.children.length > 30) list.removeChild(list.lastChild);
}

function escapeHtml(str) {
  return str.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
}

// ─────────────────────────────────────────────────────────────────────────
// MODALS
// ─────────────────────────────────────────────────────────────────────────

function showModal(id) {
  document.getElementById(`modal-${id}`).classList.remove('hidden');
}

function closeModal(id) {
  document.getElementById(id).classList.add('hidden');
}

function showCompletionModal(score, cmdCount) {
  document.getElementById('final-score').textContent = score;
  document.getElementById('final-cmds').textContent = cmdCount;
  document.getElementById('modal-complete').classList.remove('hidden');
}

function confirmReset() {
  closeModal('modal-complete');
  showModal('reset');
}

async function executeReset() {
  try {
    await fetch('/reset', { method: 'POST' });
  } catch (e) { /* ignore */ }

  closeModal('modal-reset');
  window.location.reload();
}

// ─────────────────────────────────────────────────────────────────────────
// TABS
// ─────────────────────────────────────────────────────────────────────────

function switchTab(name) {
  // Hide all tabs and dialogue boxes
  document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
  document.querySelectorAll('.dialogue-box').forEach(b => b.classList.add('hidden'));

  // Show the selected tab content
  document.querySelector(`#tab-${name}`).classList.remove('hidden');
  
  // Safely add the active class to the clicked button
  if (window.event && window.event.currentTarget) {
    window.event.currentTarget.classList.add('active');
  }
}

// ─────────────────────────────────────────────────────────────────────────
// CLOCK
// ─────────────────────────────────────────────────────────────────────────

function startClock() {
  function tick() {
    const now = new Date();
    const h = String(now.getHours()).padStart(2, '0');
    const m = String(now.getMinutes()).padStart(2, '0');
    const s = String(now.getSeconds()).padStart(2, '0');
    const el = document.getElementById('clock');
    if (el) el.textContent = `${h}:${m}:${s}`;
  }
  tick();
  setInterval(tick, 1000);
}

// ─────────────────────────────────────────────────────────────────────────
// CLOSE MODALS ON OVERLAY CLICK
// ─────────────────────────────────────────────────────────────────────────

document.querySelectorAll('.modal-overlay').forEach(overlay => {
  overlay.addEventListener('click', e => {
    if (e.target === overlay) overlay.classList.add('hidden');
  });
});

// ─────────────────────────────────────────────────────────────────────────
// RE-FOCUS TERMINAL ON CLICK ANYWHERE IN TERMINAL PANEL
// ─────────────────────────────────────────────────────────────────────────

document.getElementById('terminal-panel').addEventListener('click', () => {
  term.focus();
});