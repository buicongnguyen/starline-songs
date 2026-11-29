// © 2026 Bui Cong Nguyen · solluxlabs.com — Starline Songs player (plain JS, no build step).
// Reads index.json, lists every entry of kind "song" (the hum loop and other kinds stay out), plays them one after
// another with one <audio> element (the most reliable way to keep playing with the screen locked), and drives the
// lock screen through the Media Session API. Per-device state (favourites, last song + position, shuffle, repeat,
// volume, tab, lyrics) lives in localStorage; every access is wrapped, so the player also works without it.
'use strict';
(() => {
  const ARTIST = 'Starline · Bui Cong Nguyen';
  const ALBUM = 'Starline songs';
  const LANG = { en: 'English', vi: 'Tiếng Việt', ko: '한국어' };
  const STYLE = { mix: 'Mix', kpop: 'K-pop', cute: 'Cute', hiphop: 'Hip-hop' };
  const TABS = [
    { id: 'all', label: 'All', test: () => true },
    { id: 'en', label: 'English', test: s => !s.instrumental && s.lang === 'en' },
    { id: 'vi', label: 'Tiếng Việt', test: s => !s.instrumental && s.lang === 'vi' },
    { id: 'ko', label: '한국어', test: s => !s.instrumental && s.lang === 'ko' },
    { id: 'inst', label: 'Instrumental', test: s => !!s.instrumental },
    { id: 'fav', label: 'Favourites', test: s => S.favs.has(s.id) },
  ];
  const REPEATS = ['all', 'one', 'off'];
  const REPEAT_LABEL = { all: 'Repeat all', one: 'Repeat one', off: 'Repeat off' };
  const PRELOAD_AT = 25; // seconds before the end: start loading the next song
  const HEART = '<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20.3s-7.6-4.6-9.2-9.3C1.6 7.4 4 4.2 7.3 4.2c2 0 3.6 1.1 4.7 2.8 1.1-1.7 2.7-2.8 4.7-2.8 3.3 0 5.7 3.2 4.5 6.8-1.6 4.7-9.2 9.3-9.2 9.3z"/></svg>';

  // ---- storage (per device; never required) ----
  const KEY = 'starline-player:';
  const store = {
    get(k, d) { try { const v = localStorage.getItem(KEY + k); return v === null ? d : JSON.parse(v); } catch { return d; } },
    set(k, v) { try { localStorage.setItem(KEY + k, JSON.stringify(v)); } catch { /* private mode or full: keep going */ } },
  };
  const savedFavs = store.get('favs', []);
  const savedTab = store.get('tab', 'all');
  const savedRepeat = store.get('repeat', 'all');
  const savedVol = Number(store.get('volume', 1));

  const S = {
    songs: [], byId: new Map(),
    tab: TABS.some(t => t.id === savedTab) ? savedTab : 'all',
    favs: new Set(Array.isArray(savedFavs) ? savedFavs.filter(x => typeof x === 'string') : []),
    shuffle: store.get('shuffle', false) === true,
    repeat: REPEATS.includes(savedRepeat) ? savedRepeat : 'all',
    volume: Number.isFinite(savedVol) ? Math.min(1, Math.max(0, savedVol)) : 1,
    order: [], queue: [], qi: -1, queueTab: 'all', // order = the list as shown; queue = the play order (shuffled or not)
    cur: null, pendingSeek: 0, preloadedFor: null, errors: 0,
    lyricsOn: store.get('lyrics', false) === true, ly: null, lyCache: new Map(), lyBtns: [], lyActive: -1, lyWords: -1,
  };

  // ---- dom ----
  const $ = id => document.getElementById(id);
  const audio = $('audio');
  const pre = new Audio(); pre.preload = 'auto'; pre.muted = true;
  const ui = {
    list: $('list'), tabs: $('tabs'), playAll: $('playAll'), playAllSub: $('playAllSub'), player: $('player'),
    npCover: $('npCover'), npTitle: $('npTitle'), npSub: $('npSub'), npFav: $('npFav'), lyBtn: $('lyBtn'),
    lyrics: $('lyrics'), lyLines: $('lyLines'), lyNote: $('lyNote'), seek: $('seek'), tCur: $('tCur'), tDur: $('tDur'),
    pp: $('ppBtn'), prev: $('prevBtn'), next: $('nextBtn'), vol: $('vol'), toast: $('toast'), credit: $('credit'),
  };
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; };
  const mmss = s => { s = Math.max(0, Math.floor(Number(s) || 0)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`; };
  const longTime = s => { const m = Math.round(s / 60); return m >= 60 ? `${Math.floor(m / 60)} h ${m % 60} min` : `${m} min`; };
  const tabOf = id => TABS.find(t => t.id === id) || TABS[0];
  const tabSongs = id => S.songs.filter(tabOf(id).test);
  const langName = s => s.instrumental ? 'Instrumental' : (LANG[s.lang] || s.lang || '');
  const hues = id => { let h = 7; for (const c of id) h = (h * 31 + c.codePointAt(0)) >>> 0; const a = 250 + (h % 110); return [a, (a + 35 + ((h >>> 8) % 30)) % 360]; };
  const setFill = (input, frac) => input.style.setProperty('--p', `${Math.max(0, Math.min(1, frac || 0)) * 100}%`);
  const durOf = () => (Number.isFinite(audio.duration) && audio.duration > 0 ? audio.duration : (S.cur && S.cur.duration) || 0);

  let toastTimer = 0;
  function toast(msg) {
    ui.toast.textContent = msg; ui.toast.hidden = false;
    clearTimeout(toastTimer); toastTimer = setTimeout(() => { ui.toast.hidden = true; }, 2400);
  }

  // ---- catalog ----
  fetch('index.json', { cache: 'no-cache' })
    .then(r => { if (!r.ok) throw new Error(`index.json ${r.status}`); return r.json(); })
    .then(init)
    .catch(() => { ui.list.textContent = ''; ui.list.append(el('li', 'empty', 'The song list could not be loaded. Check the connection, then reload the page.')); });

  function init(idx) {
    S.songs = (Array.isArray(idx.songs) ? idx.songs : [])
      .filter(e => e && (e.kind || 'song') === 'song' && e.id && e.base && e.files && e.files.audio);
    for (const s of S.songs) S.byId.set(s.id, s);
    if (idx.credit) ui.credit.textContent = [idx.credit, idx.licence].filter(Boolean).join(' ');
    renderTabs(); renderList(); updateToggles(); bind(); setupMediaSession(); restore(); registerSW();
  }

  // ---- tabs + list ----
  function renderTabs() {
    ui.tabs.textContent = '';
    for (const t of TABS) {
      const b = el('button', 'tab'); b.type = 'button'; b.dataset.tab = t.id;
      b.setAttribute('aria-controls', 'list');
      const lbl = el('span', 'lbl');
      if (t.id === 'fav') lbl.insertAdjacentHTML('beforeend', HEART.replace('class="i"', 'class="i tab-heart"'));
      lbl.append(t.label); b.append(lbl, el('span', 'n', '0'));
      b.addEventListener('click', () => setTab(t.id));
      ui.tabs.append(b);
    }
    updateTabs();
  }
  function updateTabs() {
    for (const b of ui.tabs.children) {
      b.setAttribute('aria-pressed', String(b.dataset.tab === S.tab));
      const n = tabSongs(b.dataset.tab).length;
      b.querySelector('.n').textContent = `${n} song${n === 1 ? '' : 's'}`;
    }
  }
  function setTab(id) {
    S.tab = id; store.set('tab', id); updateTabs(); renderList();
  }

  function renderList() {
    const rows = tabSongs(S.tab);
    ui.list.textContent = '';
    updatePlayAll(rows);
    if (!rows.length) {
      ui.list.append(el('li', 'empty', S.tab === 'fav' ? 'No favourites yet. Tap ♥ on a song to keep it here, then play them all.' : 'No songs here yet.'));
      return;
    }
    const frag = document.createDocumentFragment();
    rows.forEach((s, i) => frag.append(rowFor(s, i)));
    ui.list.append(frag);
    markPlaying();
  }
  function cover(s, label) {
    const c = el('span', 'cover'); const [h1, h2] = hues(s.id);
    c.style.setProperty('--h1', h1); c.style.setProperty('--h2', h2); c.setAttribute('aria-hidden', 'true');
    const eq = el('span', 'eq'); eq.append(el('i'), el('i'), el('i'));
    c.append(el('span', 'num', label), eq);
    return c;
  }
  function rowFor(s, i) {
    const li = el('li', 'row'); li.dataset.id = s.id;
    const b = el('button', 'row-play'); b.type = 'button'; b.setAttribute('aria-label', `Play ${s.title}`);
    const info = el('span', 'info'), meta = el('span', 'meta');
    meta.append(el('span', 'tag', langName(s)));
    meta.append(el('span', 'len', [mmss(s.duration), s.instrumental || s.dance ? STYLE[s.style] || s.style : 'Slow'].filter(Boolean).join(' · ')));
    if (s.variantOf) meta.append(el('span', 'tag alt', 'another arrangement'));
    info.append(el('span', 'title', s.title), meta);
    b.append(cover(s, String(i + 1)), info);
    b.addEventListener('click', () => playFromList(s.id));
    li.append(b, favButton(s));
    return li;
  }
  function favButton(s) {
    const b = el('button', 'icon-btn fav'); b.type = 'button'; b.dataset.fav = s.id;
    b.innerHTML = HEART; setFavState(b, s.id);
    b.addEventListener('click', e => { e.stopPropagation(); toggleFav(s.id); });
    return b;
  }
  function setFavState(b, id) {
    const on = S.favs.has(id), s = S.byId.get(id);
    b.setAttribute('aria-pressed', String(on));
    b.setAttribute('aria-label', `${on ? 'Remove from' : 'Add to'} favourites: ${s ? s.title : id}`);
  }
  function toggleFav(id) {
    if (S.favs.has(id)) S.favs.delete(id); else S.favs.add(id);
    store.set('favs', [...S.favs]);
    for (const b of document.querySelectorAll('[data-fav]')) if (b.dataset.fav === id) setFavState(b, id);
    updateTabs();
    if (S.tab === 'fav') renderList(); else updatePlayAll(tabSongs(S.tab));
    toast(S.favs.has(id) ? '♥ Added to Favourites' : 'Removed from Favourites');
  }
  function updatePlayAll(rows) {
    ui.playAll.disabled = !rows.length;
    const total = rows.reduce((a, s) => a + (Number(s.duration) || 0), 0);
    const where = S.tab === 'all' ? '' : `${tabOf(S.tab).label} · `;
    ui.playAllSub.textContent = rows.length
      ? `${where}${rows.length} song${rows.length === 1 ? '' : 's'} · ${longTime(total)}${S.shuffle ? ' · shuffled' : ''}`
      : (S.tab === 'fav' ? 'No favourites yet' : 'No songs');
  }
  function markPlaying() {
    const id = S.cur && S.cur.id;
    for (const r of ui.list.querySelectorAll('.row')) {
      const on = r.dataset.id === id;
      r.classList.toggle('playing', on);
      if (on) r.setAttribute('aria-current', 'true'); else r.removeAttribute('aria-current');
    }
  }

  // ---- queue ----
  function shuffled(ids, firstId) {
    const rest = ids.filter(i => i !== firstId);
    for (let i = rest.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [rest[i], rest[j]] = [rest[j], rest[i]]; }
    return firstId && ids.includes(firstId) ? [firstId, ...rest] : rest;
  }
  function startQueue(ids, startId) {
    if (!ids.length) return;
    S.order = ids.slice(); S.queueTab = S.tab; S.errors = 0;
    if (S.shuffle) { S.queue = shuffled(ids, startId); S.qi = 0; }
    else { S.queue = ids.slice(); S.qi = startId ? Math.max(0, ids.indexOf(startId)) : 0; }
    load(S.queue[S.qi], 0, true);
  }
  function playAll() { startQueue(tabSongs(S.tab).map(s => s.id), null); }
  function playFromList(id) {
    if (S.cur && S.cur.id === id) { togglePlay(); return; }
    startQueue(tabSongs(S.tab).map(s => s.id), id);
  }
  function peekNext() {
    if (S.repeat === 'one' || !S.queue.length) return null;
    if (S.qi + 1 < S.queue.length) return S.queue[S.qi + 1];
    return S.repeat === 'all' && !S.shuffle ? S.queue[0] : null; // a shuffled list is dealt again at the wrap
  }
  function next(auto = false) {
    if (!S.queue.length) return;
    let i = S.qi + 1;
    if (i >= S.queue.length) {
      if (auto && S.repeat === 'off') { endOfList(); return; }
      if (S.shuffle && S.order.length > 1) {
        const last = S.queue[S.queue.length - 1];
        S.queue = shuffled(S.order, null);
        if (S.queue[0] === last) S.queue.push(S.queue.shift()); // never the same song twice in a row
      }
      i = 0;
    }
    S.qi = i; load(S.queue[i], 0, true);
  }
  function prev() {
    if (!S.cur) return;
    if (audio.currentTime > 3 || S.queue.length < 2) { seekTo(0); if (audio.paused) play(); return; }
    S.qi = S.qi > 0 ? S.qi - 1 : S.queue.length - 1;
    load(S.queue[S.qi], 0, true);
  }
  function endOfList() {
    setPlaying(false); toast('That was the last song. Repeat is off.'); save();
  }
  function setShuffle(on) {
    S.shuffle = on; store.set('shuffle', on);
    if (S.cur && S.order.length) {
      if (on) { S.queue = shuffled(S.order, S.cur.id); S.qi = 0; }
      else { S.queue = S.order.slice(); S.qi = Math.max(0, S.queue.indexOf(S.cur.id)); }
      S.preloadedFor = null;
    }
    updateToggles(); updatePlayAll(tabSongs(S.tab)); save();
    toast(on ? 'Shuffle on' : 'Shuffle off');
  }
  function cycleRepeat() {
    S.repeat = REPEATS[(REPEATS.indexOf(S.repeat) + 1) % REPEATS.length]; store.set('repeat', S.repeat);
    S.preloadedFor = null; updateToggles(); toast(REPEAT_LABEL[S.repeat]);
  }
  function updateToggles() {
    for (const b of document.querySelectorAll('[data-act="shuffle"]')) b.setAttribute('aria-pressed', String(S.shuffle));
    for (const b of document.querySelectorAll('[data-act="repeat"]')) {
      b.setAttribute('aria-pressed', String(S.repeat !== 'off'));
      b.classList.toggle('one', S.repeat === 'one');
      const lbl = b.querySelector('.rp-label');
      if (lbl) lbl.textContent = REPEAT_LABEL[S.repeat]; else b.setAttribute('aria-label', REPEAT_LABEL[S.repeat]);
    }
  }

  // ---- playback ----
  const gain = s => Math.min(1, Math.pow(10, (Number(s && s.gainDb) || 0) / 20)); // play-time level to -16 LUFS
  function applyVolume() { audio.volume = Math.min(1, Math.max(0, S.volume * gain(S.cur))); }

  function load(id, at, autoplay) {
    const s = S.byId.get(id); if (!s) return;
    S.cur = s; S.preloadedFor = null; S.pendingSeek = at > 0 ? at : 0;
    const url = new URL(s.base + s.files.audio, location.href).href;
    audio.preload = autoplay ? 'auto' : 'metadata';
    if (audio.src !== url) audio.src = url;
    else if (audio.readyState >= 1) { audio.currentTime = S.pendingSeek; S.pendingSeek = 0; }
    applyVolume(); renderNow(); setMetadata(s); updateTime();
    if (S.lyricsOn) ensureLyrics(); else S.ly = null;
    if (autoplay) play(); else setPlaying(false);
    save();
  }
  function play() {
    if (!S.cur) { playAll(); return; }
    const p = audio.play();
    if (p && p.catch) p.catch(err => { if (err && err.name !== 'AbortError') setPlaying(false); });
  }
  function togglePlay() { if (!S.cur) playAll(); else if (audio.paused) play(); else audio.pause(); }
  function seekTo(t) {
    if (!S.cur) return;
    t = Math.max(0, Math.min(Number(t) || 0, Math.max(0, durOf() - 0.25)));
    if (audio.readyState >= 1) audio.currentTime = t; else S.pendingSeek = t;
    updateTime(); updatePosition(); syncLyrics(true);
  }
  function setPlaying(on) {
    document.body.classList.toggle('is-playing', on);
    ui.pp.setAttribute('aria-label', on ? 'Pause' : 'Play');
    if (MS) MS.playbackState = on ? 'playing' : 'paused';
    if (S.cur) document.title = on ? `${S.cur.title} · Starline Songs` : 'Starline Songs';
  }
  function renderNow() {
    const s = S.cur; if (!s) return;
    ui.player.hidden = false;
    ui.npTitle.textContent = s.title;
    ui.npSub.textContent = `Starline · ${langName(s)}`;
    const [h1, h2] = hues(s.id); ui.npCover.style.setProperty('--h1', h1); ui.npCover.style.setProperty('--h2', h2);
    ui.npFav.dataset.fav = s.id; setFavState(ui.npFav, s.id);
    markPlaying(); measureBar();
  }
  function updateTime() {
    const d = durOf(), t = audio.readyState >= 1 ? audio.currentTime : S.pendingSeek;
    if (!seeking) { ui.seek.max = String(d || 1); ui.seek.value = String(t); setFill(ui.seek, d ? t / d : 0); ui.tCur.textContent = mmss(t); }
    ui.tDur.textContent = mmss(d);
  }
  function maybePreload() {
    if (!S.cur || S.preloadedFor === S.cur.id || !Number.isFinite(audio.duration)) return;
    if (audio.duration - audio.currentTime > PRELOAD_AT) return;
    S.preloadedFor = S.cur.id;
    const id = peekNext(), s = id && id !== S.cur.id && S.byId.get(id);
    if (!s) return;
    const url = new URL(s.base + s.files.audio, location.href).href;
    if (pre.src !== url) { pre.src = url; pre.load(); }
  }

  let seeking = false, lastSave = 0;
  function bind() {
    ui.playAll.addEventListener('click', playAll);
    for (const b of document.querySelectorAll('[data-act="shuffle"]')) b.addEventListener('click', () => setShuffle(!S.shuffle));
    for (const b of document.querySelectorAll('[data-act="repeat"]')) b.addEventListener('click', cycleRepeat);
    ui.pp.addEventListener('click', togglePlay);
    ui.prev.addEventListener('click', prev);
    ui.next.addEventListener('click', () => next(false));
    ui.npFav.addEventListener('click', () => { if (S.cur) toggleFav(S.cur.id); });
    ui.lyBtn.addEventListener('click', () => setLyricsOn(!S.lyricsOn));
    ui.seek.addEventListener('input', () => {
      seeking = true; const v = Number(ui.seek.value);
      ui.tCur.textContent = mmss(v); setFill(ui.seek, v / (Number(ui.seek.max) || 1));
    });
    ui.seek.addEventListener('change', () => { seeking = false; seekTo(Number(ui.seek.value)); save(); });
    ui.vol.value = String(S.volume); setFill(ui.vol, S.volume);
    ui.vol.addEventListener('input', () => {
      S.volume = Number(ui.vol.value); setFill(ui.vol, S.volume); applyVolume(); store.set('volume', S.volume);
    });

    audio.addEventListener('playing', () => {
      setPlaying(true); S.errors = 0; document.body.classList.remove('is-waiting'); updatePosition(); kickLyrics();
      if (pre.src && pre.src === audio.src) { pre.removeAttribute('src'); pre.load(); } // its bytes are in the cache now
    });
    audio.addEventListener('play', () => setPlaying(true));
    audio.addEventListener('pause', () => { setPlaying(false); updatePosition(); save(); });
    audio.addEventListener('waiting', () => document.body.classList.add('is-waiting'));
    audio.addEventListener('loadedmetadata', () => {
      if (S.pendingSeek > 0) { audio.currentTime = Math.min(S.pendingSeek, Math.max(0, audio.duration - 1)); S.pendingSeek = 0; }
      updateTime(); updatePosition();
    });
    audio.addEventListener('durationchange', updateTime);
    audio.addEventListener('seeked', () => { updateTime(); updatePosition(); syncLyrics(true); });
    audio.addEventListener('timeupdate', () => {
      updateTime(); maybePreload(); if (!raf) syncLyrics(false);
      if (Date.now() - lastSave > 4000) { lastSave = Date.now(); save(); }
    });
    audio.addEventListener('ended', () => {
      if (S.repeat === 'one') { audio.currentTime = 0; play(); return; }
      next(true);
    });
    audio.addEventListener('error', () => {
      if (!S.cur || !audio.getAttribute('src')) return;
      document.body.classList.remove('is-waiting'); setPlaying(false);
      S.errors++;
      toast(`“${S.cur.title}” could not be played${navigator.onLine === false ? ' (offline)' : ''}.`);
      if (S.errors < Math.min(5, S.queue.length)) setTimeout(() => next(true), 1500); // skip it, but do not spin through a dead list
    });

    window.addEventListener('pagehide', save);
    document.addEventListener('visibilitychange', () => { if (document.hidden) save(); else { syncLyrics(true); kickLyrics(); } });
    // Keys drive the player when nothing is focused, or when a control only has focus because it was clicked; a
    // control reached with Tab and anything typed into keep their own keys.
    let clickFocus = false;
    document.addEventListener('pointerdown', () => { clickFocus = true; }, true);
    document.addEventListener('keydown', e => {
      if (e.key === 'Tab') { clickFocus = false; return; }
      const t = e.target, tag = t.tagName, slider = tag === 'INPUT' && t.type === 'range';
      if (e.altKey || e.ctrlKey || e.metaKey || t.isContentEditable || tag === 'TEXTAREA' || tag === 'SELECT' || (tag === 'INPUT' && !slider)) return;
      if (t !== document.body && !clickFocus) return;
      if (e.key === ' ' || e.key === 'k') { e.preventDefault(); if (t !== document.body) t.blur(); togglePlay(); }
      else if (slider) return; // a clicked slider keeps its own arrow keys
      else if (e.key === 'ArrowRight' && S.cur) seekTo(audio.currentTime + 5);
      else if (e.key === 'ArrowLeft' && S.cur) seekTo(audio.currentTime - 5);
      else if (e.key === 'n') next(false);
      else if (e.key === 'p') prev();
    });
    if ('ResizeObserver' in window) new ResizeObserver(measureBar).observe(ui.player);
    window.addEventListener('resize', measureBar);
  }
  function measureBar() {
    document.documentElement.style.setProperty('--bar-h', ui.player.hidden ? '0px' : `${ui.player.offsetHeight}px`);
  }

  // ---- resume (last song + position) ----
  function save() {
    if (!S.cur) return;
    const t = audio.readyState >= 1 && audio.getAttribute('src') ? audio.currentTime : S.pendingSeek;
    store.set('resume', { id: S.cur.id, t: Math.round((t || 0) * 10) / 10, queue: S.queue, order: S.order, qi: S.qi, tab: S.queueTab });
  }
  function restore() {
    const r = store.get('resume', null);
    if (!r || typeof r !== 'object' || !S.byId.has(r.id)) return;
    const keep = a => (Array.isArray(a) ? a.filter(id => S.byId.has(id)) : []);
    S.queue = keep(r.queue); S.order = keep(r.order); S.queueTab = typeof r.tab === 'string' ? r.tab : 'all';
    if (!S.queue.includes(r.id)) { S.order = S.songs.map(s => s.id); S.queue = S.shuffle ? shuffled(S.order, r.id) : S.order.slice(); }
    if (!S.order.length) S.order = S.queue.slice();
    S.qi = S.queue.indexOf(r.id);
    const s = S.byId.get(r.id); let t = Number(r.t) || 0;
    if (t < 0 || t > (Number(s.duration) || 0) - 3) t = 0;
    load(r.id, t, false);
  }

  // ---- lock screen (Media Session) ----
  const MS = 'mediaSession' in navigator ? navigator.mediaSession : null;
  function setupMediaSession() {
    if (!MS) return;
    const on = (action, fn) => { try { MS.setActionHandler(action, fn); } catch { /* this browser lacks the action */ } };
    on('play', () => play());
    on('pause', () => audio.pause());
    on('stop', () => audio.pause());
    on('previoustrack', () => prev());
    on('nexttrack', () => next(false));
    on('seekto', d => {
      if (!S.cur || !d || !Number.isFinite(d.seekTime)) return;
      if (d.fastSeek && typeof audio.fastSeek === 'function') audio.fastSeek(d.seekTime); else seekTo(d.seekTime);
      updatePosition();
    });
    // No seekbackward / seekforward handlers: with them iOS shows 10-second skips instead of previous / next.
  }
  function setMetadata(s) {
    if (!MS || typeof MediaMetadata !== 'function') return;
    const key = s.instrumental ? 'inst' : (LANG[s.lang] ? s.lang : 'all');
    const abs = p => new URL(p, location.href).href;
    try {
      MS.metadata = new MediaMetadata({
        title: s.title, artist: ARTIST, album: `${ALBUM} · ${langName(s)}`,
        artwork: [
          { src: abs(`player/art/${key}-512.jpg`), sizes: '512x512', type: 'image/jpeg' },
          { src: abs('player/icons/icon-192.png'), sizes: '192x192', type: 'image/png' },
        ],
      });
    } catch { /* metadata is a nicety */ }
  }
  function updatePosition() {
    if (!MS || typeof MS.setPositionState !== 'function') return;
    const d = audio.duration; if (!Number.isFinite(d) || d <= 0) return;
    try { MS.setPositionState({ duration: d, playbackRate: audio.playbackRate || 1, position: Math.min(d, Math.max(0, audio.currentTime)) }); } catch { /* ignore */ }
  }

  // ---- lyrics ----
  function setLyricsOn(on) {
    S.lyricsOn = on; store.set('lyrics', on);
    ui.lyrics.hidden = !on; ui.lyBtn.setAttribute('aria-pressed', String(on));
    if (on) { ensureLyrics(); kickLyrics(); }
    measureBar();
  }
  async function ensureLyrics() {
    const s = S.cur;
    if (!s) { S.ly = null; renderLyrics(); return; }
    if (S.ly && S.ly.id === s.id) { renderLyrics(); return; }
    const cached = S.lyCache.get(s.id);
    S.ly = cached || { id: s.id, state: s.files.lyrics ? 'loading' : 'none', lines: [] };
    renderLyrics();
    if (cached || !s.files.lyrics) return;
    const ly = S.ly;
    try {
      const r = await fetch(s.base + s.files.lyrics); if (!r.ok) throw new Error(String(r.status));
      const j = await r.json();
      ly.lines = (Array.isArray(j.lines) ? j.lines : []).filter(l => Number.isFinite(l.t) && Number.isFinite(l.e) && l.text);
      ly.state = ly.lines.length ? 'ok' : 'none';
      S.lyCache.set(s.id, ly);
    } catch { ly.state = 'error'; }
    if (S.ly === ly) renderLyrics();
  }
  function renderLyrics() {
    const ol = ui.lyLines, s = S.cur, ly = S.ly;
    ol.textContent = ''; S.lyActive = -1; S.lyWords = -1; S.lyBtns = [];
    ui.lyNote.textContent = s ? s.title : '';
    const msg = !s ? 'Play a song to see its lyrics.'
      : s.instrumental ? 'Instrumental: no words, just the music.'
        : !ly || ly.state === 'loading' ? 'Loading the lyrics…'
          : ly.state === 'none' ? 'No lyrics for this song.'
            : ly.state === 'error' ? 'The lyrics could not be loaded.' : '';
    if (msg) { ol.append(el('li', 'ly-empty', msg)); return; }
    ly.lines.forEach((line, i) => {
      if (line.section) ol.append(el('li', 'ly-sec', line.section));
      const li = el('li'), b = el('button', 'ly-line'); b.type = 'button'; b.dataset.i = String(i);
      const words = (Array.isArray(line.words) ? line.words : []).filter(w => String(w.w || '').trim() && Number.isFinite(w.t));
      if (words.length && words.map(w => w.w).join(' ') === String(line.text).trim()) {
        words.forEach((w, k) => { if (k) b.append(' '); b.append(el('span', 'w', w.w)); });
        b._words = words;
      } else b.textContent = line.text;
      b.addEventListener('click', () => { seekTo(line.t); if (audio.paused) play(); });
      li.append(b); ol.append(li); S.lyBtns.push(b);
    });
    syncLyrics(true);
  }
  function syncLyrics(force) {
    if (!S.lyricsOn || !S.ly || S.ly.state !== 'ok' || !S.cur || S.ly.id !== S.cur.id) return;
    const L = S.ly.lines, t = audio.readyState >= 1 ? audio.currentTime : S.pendingSeek;
    let a = -1; for (let i = 0; i < L.length && L[i].t <= t + 0.15; i++) a = i;
    const btns = S.lyBtns;
    if (a !== S.lyActive || force) {
      btns.forEach((b, i) => { b.classList.toggle('active', i === a); b.classList.toggle('past', i < a); });
      S.lyActive = a; S.lyWords = -1;
      const box = ui.lyLines, target = a >= 0 ? btns[a] : null;
      const top = target ? Math.max(0, target.offsetTop - box.clientHeight * 0.36) : 0;
      if (force || reduceMotion.matches) box.scrollTop = top; else box.scrollTo({ top, behavior: 'smooth' });
    }
    const b = a >= 0 ? btns[a] : null;
    if (b && b._words) {
      let n = 0; while (n < b._words.length && b._words[n].t <= t + 0.05) n++;
      if (n !== S.lyWords) { b.querySelectorAll('.w').forEach((w, k) => w.classList.toggle('sung', k < n)); S.lyWords = n; }
    }
  }
  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
  let raf = 0;
  function lyricsLoop() { raf = 0; syncLyrics(false); kickLyrics(); }
  function kickLyrics() { if (!raf && S.lyricsOn && !audio.paused && !document.hidden) raf = requestAnimationFrame(lyricsLoop); }

  // ---- install / offline shell ----
  function registerSW() {
    if (!('serviceWorker' in navigator) || !(location.protocol === 'https:' || ['localhost', '127.0.0.1'].includes(location.hostname))) return;
    navigator.serviceWorker.register('sw.js').catch(() => { /* the page works without it */ });
  }

  // initial UI state that does not need the catalog
  ui.lyrics.hidden = !S.lyricsOn; ui.lyBtn.setAttribute('aria-pressed', String(S.lyricsOn));

  // For tests and the console: a read-only view of the player.
  window.starlinePlayer = Object.freeze({
    audio,
    state: () => ({
      cur: S.cur && S.cur.id, queue: S.queue.slice(), order: S.order.slice(), qi: S.qi, tab: S.tab, shuffle: S.shuffle,
      repeat: S.repeat, favs: [...S.favs], preload: pre.getAttribute('src') ? pre.src : '', lyActive: S.lyActive, lyWords: S.lyWords,
      songs: S.songs.length,
    }),
  });
})();
