/* Issue #76: shared, local-only interaction fixtures for the existing prototypes. */
(() => {
  const admin = typeof stateOf === 'function';
  const defaults = { presence: null, following: false, loose: false, leader: 'Ilya', cards: true, ownCard: false, leaderCard: false, peopleMenu: false, notice: '', denied: false, offline: false, alone: false, chain: false, cooldown: false, links: null, secondary: false, idle: false, saturated: false, editor: false, saved: 'Review', draft: 'Review', secondaryDraft: null, ownerPage: null, receivedMoves: 0, otherPage: null, pending: null, absent: null, panelQueries: null };
  Object.assign(DEF, defaults);
  Object.assign(S, defaults);
  const cases = [
    ['76.1', 'People on this page', { peopleMenu: true }],
    ['76.2', 'Following Ilya', { following: true }],
    ['76.3', 'My frame · return to Ilya', { following: true, loose: true }],
    ['76.4', 'My card and the leader’s card', { following: true, ownCard: true, leaderCard: true }],
    ['76.5', 'Take the lead', { following: true, leader: 'Olga', chain: true, peopleMenu: true }],
    ['76.6', 'A following cycle is refused', { following: true, chain: false, peopleMenu: true, notice: 'Olga follows you. Following her would create a cycle.' }],
    ['76.7', 'The leader reconnects', { following: true, offline: true }],
    ['76.8', 'Access revoked · content stays closed', { following: true, denied: true }],
    ['76.9', 'Alone on the page', { alone: true }],
    ['76.10', 'Phone · following and a loose frame', { phone: true, following: true, loose: true }],
    ['76.11', 'Phone · people and hand-over', { phone: true, following: true, leader: 'Olga', peopleMenu: true, chain: true }],
    ['76.12', 'Phone · shared cards', { phone: true, following: true, leaderCard: true }],
    ['76.13', 'Seven people · private groups', { following: true, leader: 'Olga', links: { You: 'Olga', Olga: 'Ilya', Vera: 'Ilya', Nina: 'Max' } }],
    ['76.14', 'Two tabs on the same page', { following: true, editor: true }],
    ['76.15', 'Unsaved edits before following', { editor: true, draft: 'Review draft' }],
    ['76.16', 'Collaboration capacity reached', { saturated: true, editor: true }],
    ['76.17', 'A hand-over with a private draft', { leader: 'You', editor: true, draft: 'Private draft' }],
  ];
  SCREENS.unshift(['Presence and following · #76', cases.map(([id, title, extra]) => [id, title, {
    ...defaults, ...(admin ? { screen: 'frame', fpage: 'users', adminTime: ['76.3', '76.4', '76.8'].includes(id) ? 'diff' : 'now' } : { view: 'canvas', mode: 'split' }),
    phone: false, presence: id, ...extra,
    ...(!admin && extra.loose ? { cam: { a: null, b: { x: -140, y: -60, k: .8 } } } : {}),
  }])]);
  const descriptions = {
    '76.13': 'You follow Olga, Olga and Vera follow Ilya, Nina follows Max, and Oleg is independent. Open People, then split the first group.',
    '76.14': 'Switch between your two tabs. Only the tab that started following shares pointers. Switch the leader’s active page while watching the following tab.',
    '76.15': 'Edit your private draft and follow someone. Try cancel, save or discard. Clearing the required field demonstrates a failed save.',
    '76.16': 'Ordinary editing works while collaboration is full. Release a simulated server slot and watch the header recover automatically.',
    '76.17': 'Edit your draft, then let Olga take the lead. Stop following to resume editing the preserved private draft.',
    '76.1': 'Click a participant to follow. Counts include indirect followers. People on the same page keep their own filters and moment until they follow.',
    '76.2': 'The group follows Ilya’s page, filters, mode and moment across core and plugin pages. Use the fixture controls below to move the leader; Stop following or Escape ends following.',
    '76.3': 'Pan or zoom without leaving the group. The target above the zoom controls restores the leader’s frame. Page, filters and moment still follow while the frame is loose.',
    '76.4': 'Cards and tooltips has one switch per person. Turn yours off to hide your own card; the leader’s card remains while their switch is on. The fixture control below changes the leader’s switch.',
    '76.5': 'You → Olga → Ilya. Take the lead makes everyone follow you directly, including Ilya. A hand-over by Olga is available in the fixture controls; everyone except the new leader waits three seconds.',
    '76.6': 'Olga follows you in this fixture. Follow is refused rather than forming a cycle. The current following relationship stays intact.',
    '76.7': 'A dropped connection keeps the participant visible briefly. The fixture advances the grace period explicitly; removal then ends following with a notice.',
    '76.8': 'Current access is checked even in history and A/B. The page, pointers and cards reveal no record after access is revoked. Following never grants administrator rights.',
    '76.9': 'Only your presence is sent while alone. No room creation, link or name dialog is needed.',
    '76.10': 'The phone keeps the same text size and controls. The people button opens the group sheet; the target restores the loose frame without ending following.',
    '76.11': 'The group sheet is usable on a phone. Take the lead is available only to group members. Counts and the follow chain remain visible.',
    '76.12': 'The shared card is anchored to the same record and uses the space available on a phone. Closing your own cards does not change the leader’s switch.',
  };
  for (const [id, title] of cases) NOTES[id] = [title, [descriptions[id], 'Interactive fixtures only: no connection, invitation or database change is made.']];
  const btn = (label, action, cls = '') => `<button class="p76-button ${cls}" data-p76="${action}">${label}</button>`;
  const people = {
    Ilya: ['Ilya Petrov', 'IP', '#0284c7'], Olga: ['Olga Smirnova', 'OS', '#a16207'],
    You: ['Anna · you', 'AK', '#475569'], Vera: ['Vera Sokolova', 'VS', '#047857'],
    Nina: ['Nina', 'NI', '#7e22ce'], Max: ['Max', 'MX', '#b91c1c'], Oleg: ['Oleg', 'OL', '#4338ca'],
  };
  function links() {
    if (S.links) return S.links;
    const initial = {};
    if (S.chain) initial.Olga = 'Ilya';
    if (S.presence === '76.6') initial.Olga = 'You';
    if (S.following) initial.You = S.leader;
    if (S.leader === 'You') Object.assign(initial, { Ilya: 'You', Olga: 'You' });
    return S.links = initial;
  }
  function path(person) {
    const result = [person];
    while (links()[person]) {
      person = links()[person];
      result.push(person);
    }
    return result;
  }
  function roster() {
    if (S.alone) return ['You'];
    return (S.presence === '76.13' ? Object.keys(people) : ['Ilya', 'Olga', 'You']).filter(p => p !== S.absent);
  }
  function group() {
    return roster().filter(p => path(p).at(-1) === path('You').at(-1));
  }
  function count(person) {
    return roster().filter(p => path(p).slice(1).includes(person)).length;
  }
  function avatar(person, index) {
    const [name, initials, colour] = people[person];
    const followers = count(person);
    return `<button class="p76-avatar ${index ? 'p76-second' : ''}" style="--person:${colour}" data-p76="people" aria-label="${name} · ${followers} followers">${initials}${followers ? '<small>' + followers + '</small>' : ''}</button>`;
  }
  function follow(person) {
    S.links = { ...links(), You: person };
    Object.assign(S, { following: true, leader: person, loose: false, peopleMenu: false, notice: '', pending: null, idle: false });
  }
  function stop() {
    const next = { ...links() };
    delete next.You;
    Object.assign(S, { links: next, following: false, loose: false, leader: 'You', leaderCard: false, peopleMenu: false, notice: 'Following stopped. This is your own view.' });
  }
  function handover(person) {
    const next = { ...links() };
    for (const member of group()) {
      if (member === person) delete next[member];
      else next[member] = person;
    }
    Object.assign(S, { links: next, following: person !== 'You', leader: person, loose: false, peopleMenu: false, idle: false });
  }
  const readOnly = () => S.following && !S.secondary;
  const pageKey = admin ? 'fpage' : 'view';
  const initialPage = admin ? 'users' : 'canvas';
  const alternatePage = admin ? 'organization' : 'table';
  function pageRoster() {
    if (S.presence !== '76.14') return roster();
    const leaderPage = S.secondary ? S.ownerPage : S[pageKey];
    return roster().filter(person => person === 'You' || (person === S.leader ? leaderPage : initialPage) === S[pageKey]);
  }
  function draftKey() { return S.secondary ? 'secondaryDraft' : 'draft'; }
  function guardEditor(app) {
    for (const el of app.querySelectorAll('[data-p76-locked]')) {
      el.removeAttribute('data-p76-locked');
      el.removeAttribute('inert');
      if ('disabled' in el) el.disabled = false;
    }
    if (!admin || !readOnly()) return;
    for (const el of app.querySelectorAll('form input, form button[type=submit], [onclick]')) {
      if (!el.matches('form input, form button[type=submit]') && !/setUser\(|setAdmin\(|withdraw\(|resend\(|sendInvite\(|editJob:true|pop:'(?:invite|policy|switch)'|whoInv:/.test(el.getAttribute('onclick'))) continue;
      if (el.disabled || el.inert) continue;
      el.dataset.p76Locked = '';
      el.inert = true;
      if ('disabled' in el) el.disabled = true;
    }
  }
  const panelFrame = () => document.querySelector('.demo-admin-frame');
  const panelApi = () => panelFrame()?.contentWindow?.demoPanel;
  if (admin) window.demoAdministration = {
    writable: () => !readOnly() && !S.denied && S.adminTime === 'now',
    address() {
      const query = new URLSearchParams(S.panelQueries?.[S.fpage]);
      query.delete('at'); query.delete('_against');
      if (S.adminTime !== 'now') query.set('at', S.adminTime === 'past' ? '2026-11-10T12:00:00Z' : '2026-11-12T12:00:00Z');
      if (S.adminTime === 'diff') query.set('_against', '2026-11-10T12:00:00Z');
      return '/demo/settings/' + S.fpage + '?' + query;
    },
    rememberQuery(search) { S.panelQueries = {...S.panelQueries, [S.fpage]:search}; },
    seed() {
      const person = id => id && au(id) ? {id, name:au(id).name} : null;
      const stamp = date => date ? new Date(date.replace(/(Nov|Oct)(?:,? )?/, '$1 2026 ') + ' UTC').toISOString() : null;
      return {
        users: USERS.map(u => ({id:u.id, account_id:u.id, name:u.name, email:u.email, state:u.st, is_admin:isAdmin(u.id),
          job_title:u.job_title || '', appeared:u.by ? 'invited' : 'registered', invited_by:person(u.by),
          created_at:stamp(u.since), changed_at:stamp(u.since), last_sign_in_at:null})),
        invitations: INVITES.map(i => ({id:i.id,email:i.email,state:invState(i),is_admin:i.admin,invited_by:person(i.by),
          sent_at:stamp(i.sent),letter_sent_at:stamp(i.sent),expires_at:stamp(i.expires),decided_at:stamp(i.decided?.split(' · ')[0]),
          decided_by:i.decided ? person('ak') : null,by_setting:false,accepted_user:person(i.user)})),
      };
    },
    view() {
      const visible = !S.secondary && !S.idle && !S.saturated && !S.denied;
      return {locked: readOnly(), cards:S.cards, peers: visible ? group().filter(p => p !== 'You' && !(S.offline && p === S.leader)).map(p => [p, people[p][2]]) : []};
    },
    move: loosen,
    cards() { S.cards = !S.cards; mount(); },
    outside() { if (S.peopleMenu) { S.peopleMenu = false; mount(); } },
    escape() { if (S.following && !S.secondary) { stop(); mount(); } },
  };
  if (admin) window.addEventListener('message', event => {
    if (event.source !== panelFrame()?.contentWindow || event.origin !== location.origin) return;
    if (event.data?.type === 'panel.now') go({adminTime:'now'});
    if (event.data?.type === 'panel.open' && event.data.owner === 'core' && event.data.path === '/settings/users') {
      S.panelQueries = {...S.panelQueries, users:new URLSearchParams(event.data.query).toString()};
      go({fpage:'users'});
    }
  });
  const originalRender = render;
  const boundSurfaces = new WeakSet();
  render = function () { originalRender(); mount(); };
  function mount() {
    const app = document.getElementById('app');
    app.classList.toggle('p76-active', !!S.presence);
    if (!S.presence) return;
    const header = app.querySelector(admin ? '.mx-top' : '.hdr');
    if (!header) return;
    // Refresh only our controls and overlays; the page keeps its DOM and drafts.
    app.querySelectorAll('.p76-editor,.p76-prompt,.p76-controls,.p76-sheet,.p76-pointer,.p76-card,.p76-bottom,.p76-target,.p76-notice,.p76-card-divider,[data-p76="cards"]').forEach(el => el.remove());
    const oldPeople = header.querySelector('.room');
    const slot = header.querySelector('[data-slot="presence"]');
    const controls = document.createElement('div');
    controls.className = 'p76-controls';
    controls.innerHTML = `<div class="p76-people">
      ${S.saturated ? '<span role="status">Collaborative viewing is temporarily unavailable</span>' : pageRoster().filter(p => p !== 'You').map(avatar).join('') || btn('People', 'people')}
    </div><div class="p76-follow">
      ${readOnly() ? `<button class="p76-status" data-p76="people" title="Following ${S.leader}${S.loose ? ' · my frame' : ''}${S.offline ? ' · reconnecting' : ''}"><span class="p76-status-prefix">Following </span>${S.leader}<span class="p76-status-detail">${S.offline ? ' · reconnecting…' : ''}${S.loose ? ' · my frame' : ''}</span></button>${btn('Take the lead', 'lead', 'p76-header-lead')}` : group().length > 1 && !S.secondary && !S.saturated ? '<button class="p76-status" data-p76="people">You lead</button>' : ''}
    </div>`;
    if (slot) slot.append(controls);
    else if (oldPeople) oldPeople.replaceWith(controls);
    else header.insertBefore(controls, header.querySelector('.pill'));
    const surface = app.querySelector(admin ? '.mx-panel' : '.content');

    if (S.denied && surface) surface.innerHTML = '<div class="p76-denied"><h2>This page is no longer available</h2><p>Your current access does not allow this page.</p><p>Shared cards and pointers are hidden.</p></div>';
    if (S.peopleMenu) app.insertAdjacentHTML('beforeend', `<section class="p76-sheet" aria-label="People on this page"><div class="p76-sheet-head"><b>People on this page</b></div><p class="p76-muted">Severny Veter · ${admin ? 'Settings / ' + (SETTINGS_NODES.find(n => n.key === S.fpage)?.title || 'Settings') : 'Panel test'}</p>
      ${pageRoster().map(person => `<div class="p76-person"><b>${people[person][0]}</b><span><small>${count(person)} followers${links()[person] ? ' · follows ' + links()[person] : ''}${S.offline && person === S.leader ? ' · reconnecting…' : ''}</small></span>${person !== 'You' && !S.secondary ? btn('Follow ' + person, 'join-' + person) : ''}</div>`).join('')}
      <div class="p76-menu-actions">${readOnly() ? btn('Take the lead', 'lead', 'p76-menu-lead') + btn('Stop following', 'stop') : ''}</div><p class="p76-muted">Following shares page, filters and time. Your unsent edits stay private.</p></section>`);
    if (S.cooldown) app.querySelectorAll('[data-p76="lead"]').forEach(button => { button.disabled = true; button.textContent = 'Take the lead · wait 3s'; });
    if (!S.denied) {
      if (!S.secondary && !S.idle && !S.saturated) {
        const anchors = [...app.querySelectorAll(admin ? '.user-directory tbody tr td:first-child, .admin-surface h3, .admin-object[data-room-anchor]' : '.cv[data-side="b"] .ent, .cv[data-side="b"] .vrow')];
        const peers = group().filter(p => p !== 'You' && !(S.offline && p === S.leader));
        peers.forEach((person, index) => {
          const anchor = anchors[index % anchors.length];
          if (!anchor) return;
          anchor.classList.add('p76-anchor');
          anchor.insertAdjacentHTML('beforeend', `<span class="p76-pointer" style="background:${people[person][2]}">${person}</span>`);
        });
      }
      if (S.cards && S.ownCard) app.insertAdjacentHTML('beforeend', card('Your card', false));
      if (readOnly() && S.leaderCard) app.insertAdjacentHTML('beforeend', card(S.leader + '’s card', true));
    }
    if (!S.denied) {
      // Reuse HoverCardsButton's icon and placement from the ERD zoom toolbar.
      const label = S.cards ? 'Hide cards on hover' : 'Show cards on hover';
      const toggle = `<button class="vb ${S.cards ? 'on' : ''}" data-p76="cards" aria-pressed="${S.cards}" aria-label="${label}" title="${label}"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 5.5A1.5 1.5 0 0 1 5.5 4h13A1.5 1.5 0 0 1 20 5.5v10a1.5 1.5 0 0 1-1.5 1.5H11l-3.5 3.5V17h-2A1.5 1.5 0 0 1 4 15.5z"/><path d="M8 9h8M8 12.5h5"/></svg></button>`;
      if (admin) window.demoAdministration.cardToggle = toggle;
      if (admin && !panelFrame()) surface?.insertAdjacentHTML('beforeend', `<div class="p76-bottom">${toggle}</div>`);
      else app.querySelectorAll('.zoombar').forEach(bar => bar.insertAdjacentHTML('beforeend', `<span class="tdiv p76-card-divider"></span>${toggle}`));
    }
    if (admin) panelApi()?.refresh();
    guardEditor(app);
    if (S.editor && !S.denied) {
      app.insertAdjacentHTML('beforeend', `<section class="p76-editor"><label>Private draft <input aria-label="Private draft" ${readOnly() ? 'readonly' : ''}></label>${readOnly() ? '<span>Read only while following</span>' : btn('Save', 'save')}</section>`);
      app.querySelector('.p76-editor input').value = S[draftKey()] ?? S.saved;
    }
    if (S.pending) app.insertAdjacentHTML('beforeend', `<section class="p76-prompt" role="dialog" aria-label="Unsaved edits"><b>Save your edits before following ${S.pending}?</b><div>${btn('Save and follow', 'save-follow')}${btn('Discard and follow', 'discard-follow')}${btn('Cancel', 'cancel-follow')}</div></section>`);
    mountReturnTarget();
    if (S.notice) app.insertAdjacentHTML('beforeend', `<div class="p76-notice" role="status">${S.notice}</div>`);
    const [title, notes] = NOTES[S.presence];
    document.getElementById('cap').textContent = `${S.presence} · ${title} — ${S.phone ? 'phone' : 'desktop'}, interactive fixture`;
    const actions = [];
    if (readOnly() && !S.denied && !S.offline) actions.push(['Leader moves to another page', 'navigate'], ['Leader toggles cards', 'leader-card']);
    if (!S.secondary && group().includes('Olga')) actions.push(['Olga takes the lead', 'handover']);
    if (admin && readOnly() && !S.offline && !S.denied && panelFrame()) {
      const next = {now:'Leader opens history', past:'Leader compares A and B', diff:'Leader returns to Now'};
      actions.push([next[S.adminTime], 'leader-moment']);
    }
    if (S.presence === '76.7') {
      if (S.offline) actions.push(['Leader reconnects at 8 s', 'reconnect'], ['Advance to 15 s · disconnect expires', 'expire']);
      else if (S.absent) actions.push(['Leader returns after expiry', 'reconnect']);
      else if (readOnly()) actions.push(['Disconnect leader', 'disconnect']);
    }
    if (group().length > 1 && !S.secondary && !S.denied) actions.push(S.idle ? ['Move pointers again', 'motion'] : ['Pointers idle for 10 seconds', 'idle']);
    if (!S.denied) actions.push(['Open my card', 'own-card']);
    if (S.presence === '76.13' && links().Olga === 'Ilya') actions.push(['Olga stops following Ilya', 'split']);
    if (S.presence === '76.14') actions.push([S.secondary ? 'Return to following tab' : 'Open independent tab', 'tab'], ['Leader uses another tab', 'active-tab'], ['Move my pointer in this tab', 'send-motion']);
    if (S.saturated) actions.push(['Release server slot', 'release']);
    document.getElementById('notes').innerHTML = `<h2>${S.presence} · ${title}</h2><p>${notes[0]}</p><div class="p76-fixtures"><b>Prototype controls</b>${actions.map(([label, action]) => btn(label, action)).join('')}</div><p>${notes[1]}</p><a href="${admin ? '../../079-time-scale/mockup/index.html' : '../../072-maxitor-core/mockup/index.html'}?screen=76.2#76.2">${admin ? 'Canvas and comparison scenarios' : 'Administration scenarios'}</a>`;
    app.querySelectorAll('.cv, .admin-mockup-canvas, .mx-panel-own').forEach(canvas => {
      if (boundSurfaces.has(canvas)) return;
      boundSurfaces.add(canvas);
      if (canvas.matches('.cv')) {
        // The existing camera handler consumes a wheel event only when it moves.
        canvas.addEventListener('wheel', event => { if (event.defaultPrevented) loosen(); }, { passive: true });
        canvas.addEventListener('mousedown', () => {
          const before = JSON.stringify(S.cam[canvas.dataset.side]);
          const moved = () => { if (JSON.stringify(S.cam[canvas.dataset.side]) !== before) loosen(); };
          window.addEventListener('mousemove', moved);
          window.addEventListener('mouseup', () => window.removeEventListener('mousemove', moved), { once: true });
        });
        canvas.querySelectorAll('[data-z]').forEach(button => button.addEventListener('click', loosen));
      } else {
        canvas.addEventListener('scroll', () => { if (canvas.scrollTop || canvas.scrollLeft) loosen(); }, { passive: true });
      }
    });
    fit();
    placePeopleSheet();
  }
  function card(title, shared) {
    return `<section class="p76-card ${shared ? 'shared' : 'own'}" aria-label="${title}"><div class="p76-sheet-head"><b>${title}</b>${!shared ? btn('Close', 'own-card') : ''}</div><h3>${admin ? 'Anna Kovaleva' : 'Payment'}</h3><p>${admin ? 'Administrator · Active' : 'amount · int → decimal'}</p><small>${shared ? 'Shown by the leader' : 'Visible only to you'} · read only</small></section>`;
  }
  function placePeopleSheet() {
    const app = document.getElementById('app');
    const sheet = app.querySelector('.p76-sheet');
    const people = app.querySelector('.p76-people');
    if (!sheet || !people) return;
    const frame = app.getBoundingClientRect();
    const anchor = people.getBoundingClientRect();
    const scale = frame.width / app.offsetWidth;
    const top = (anchor.bottom - frame.top) / scale + 8;
    const left = (anchor.left - frame.left) / scale;
    sheet.style.top = `${top}px`;
    sheet.style.left = `${Math.max(8, Math.min(left, app.clientWidth - sheet.offsetWidth - 8))}px`;
    sheet.style.maxHeight = `${Math.max(0, app.clientHeight - top - 8)}px`;
  }
  window.addEventListener('resize', placePeopleSheet);
  function mountReturnTarget() {
    if (!readOnly() || !S.loose || S.denied) return;
    const colour = { Ilya: '#0284c7', Olga: '#ca8a04' }[S.leader];
    const label = `Return to ${S.leader}’s frame`;
    // Material UI's MyLocation icon, using the same colour as the participant disk.
    const icon = '<svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M12 8c-2.21 0-4 1.79-4 4s1.79 4 4 4 4-1.79 4-4-1.79-4-4-4m8.94 3c-.46-4.17-3.77-7.48-7.94-7.94V1h-2v2.06C6.83 3.52 3.52 6.83 3.06 11H1v2h2.06c.46 4.17 3.77 7.48 7.94 7.94V23h2v-2.06c4.17-.46 7.48-3.77 7.94-7.94H23v-2zM12 19c-3.87 0-7-3.13-7-7s3.13-7 7-7 7 3.13 7 7-3.13 7-7 7"/></svg>';
    const surface = document.querySelector(admin ? '#app .mx-panel' : '#app .content');
    if (!surface || surface.querySelector('.p76-target')) return;
    surface.insertAdjacentHTML('beforeend', `<button type="button" class="p76-target" data-p76="return" style="--leader-colour:${colour}" title="${label}" aria-label="${label}">${icon}</button>`);
  }
  function loosen() {
    if (!readOnly() || S.loose || S.denied) return;
    S.loose = true;
    const app = document.getElementById('app');
    mountReturnTarget();
    const status = app.querySelector('.p76-status'); if (status) { status.title += ' · my frame'; const detail = status.querySelector('.p76-status-detail'); if (detail) detail.textContent += ' · my frame'; }
  }
  document.addEventListener('input', event => {
    if (event.target.matches('.p76-editor input') && !readOnly()) S[draftKey()] = event.target.value;
  });
  let handoverTimer;
  function startCooldown() {
    S.cooldown = true;
    clearTimeout(handoverTimer);
    handoverTimer = setTimeout(() => { S.cooldown = false; if (S.presence) mount(); }, 3000);
  }
  document.addEventListener('click', event => {
    const control = event.target.closest('[data-p76]');
    const fromNavigator = event.composedPath().some(node => node.id === 'nav');
    if (S.peopleMenu && !fromNavigator && !event.target.closest('.p76-sheet') && control?.dataset.p76 !== 'people') {
      S.peopleMenu = false;
      document.querySelector('.p76-sheet')?.remove();
    }
    if (!control) return;
    // A collaboration button is not a click on the canvas underneath it.
    event.stopPropagation();
    const action = control.dataset.p76;
    if (action.startsWith('join-') && !pageRoster().includes(action.slice(5))) return;
    if (action === 'leader-moment' && admin && readOnly() && !S.offline && !S.denied) {
      S.adminTime = {now:'past', past:'diff', diff:'now'}[S.adminTime];
      const header = document.querySelector('.mx-slot-moment');
      if (header) header.innerHTML = pill();
      panelApi()?.syncMoment(window.demoAdministration.address(), S.loose);
    }
    if (action === 'people') S.peopleMenu = !S.peopleMenu;
    if (action.startsWith('join-')) {
      const person = action.slice(5);
      const native = document.querySelector('input[name=job_title]');
      const dirtyPanel = admin && panelApi()?.draft();
      if (path(person).includes('You')) S.notice = 'Cannot follow ' + person + ' because this would create a cycle.';
      else if (dirtyPanel || (S.editor && S.draft !== S.saved) || (native && native.value !== native.defaultValue)) {
        S.pending = person;
        S.peopleMenu = false;
        S.notice = '';
      } else follow(person);
    }
    if (action === 'stop') stop();
    if (action === 'lead' && readOnly() && !S.cooldown) {
      handover('You');
      startCooldown();
      S.notice = 'You took the lead. Everyone in your group now follows you directly.';
    }
    if (action === 'handover' && !S.secondary && group().includes('Olga') && !S.cooldown) {
      const privateEdit = admin && panelApi()?.draft();
      if (privateEdit) Object.assign(S, {editor:true, saved:privateEdit.saved, draft:privateEdit.value});
      const input = document.querySelector('input[name=job_title]');
      if (input && input.value !== input.defaultValue) {
        S.editor = true;
        S.saved = input.defaultValue;
        S.draft = input.value;
      }
      handover('Olga');
      startCooldown();
      S.notice = 'Olga took the lead. Your private draft stays here.';
    }
    if (action === 'split') {
      const next = { ...links() };
      delete next.Olga;
      S.links = next;
      S.notice = 'Olga and her followers have left Ilya’s group.';
    }
    if (action === 'tab') {
      if (S.secondary) S.otherPage = S[pageKey];
      else S.ownerPage = S[pageKey];
      S.secondary = !S.secondary;
      S[pageKey] = (S.secondary ? S.otherPage : S.ownerPage) || initialPage;
      S.peopleMenu = false;
      S.notice = S.secondary ? 'Your independent tab' : 'Your following tab';
      render();
      return;
    }
    if (action === 'cancel-follow') { S.pending = null; S.notice = ''; }
    if (admin && S.pending && panelApi()?.draft() && (action === 'save-follow' || action === 'discard-follow')) {
      if (!panelApi().resolveDraft(action === 'save-follow')) {
        S.notice = 'Save failed. Enter a value to save your draft.';
        mount();
        return;
      }
    }
    if (action === 'save' || action === 'save-follow' || action === 'discard-follow') {
      const input = document.querySelector('input[name=job_title]');
      const nativeDirty = input && input.value !== input.defaultValue;
      const value = nativeDirty ? input.value : (S[draftKey()] ?? S.saved);
      if (readOnly()) return;
      if (action !== 'discard-follow' && !value.trim()) S.notice = 'Save failed. Enter a value to save your draft.';
      else {
        if (nativeDirty && action === 'save-follow') setUser(S.usr, {job_title: value});
        if (nativeDirty && action === 'discard-follow') input.value = input.defaultValue;
        if (action === 'discard-follow') S[draftKey()] = S.saved;
        else S.saved = value;
        if (S.pending) follow(S.pending);
        else S.notice = 'Saved in this tab.';
      }
    }
    if (action === 'release' && S.saturated) {
      const scenario = S.presence;
      setTimeout(() => { if (S.presence === scenario && S.saturated) { S.saturated = false; mount(); } }, 300);
    }
    if (action === 'reconnect') { S.offline = false; S.absent = null; S.notice = readOnly() ? 'Leader reconnected. Following resumed.' : 'Leader is back on the page.'; }
    if (action === 'disconnect' && readOnly()) S.offline = true;
    if (action === 'cards') S.cards = !S.cards;
    if (action === 'own-card') S.ownCard = !S.ownCard;
    if (action === 'leader-card' && readOnly() && !S.offline) S.leaderCard = !S.leaderCard;
    if (action === 'expire' && S.offline) {
      const lost = S.leader;
      stop();
      S.offline = false;
      S.absent = lost;
      S.notice = lost + ' disconnected after 15 seconds. Following ended on this page.';
    }
    if (action === 'send-motion') {
      if (readOnly() && !S.offline && !S.denied) S.receivedMoves++;
      S.notice = 'Pointer samples received by the group from your tabs: ' + S.receivedMoves;
    }
    if (action === 'idle') S.idle = true;
    if (action === 'motion') S.idle = false;
    if (action === 'return') {
      S.loose = false;
      if (!admin) {
        Object.values(GLIDES).forEach(cancelAnimationFrame);
        S.cam = { a: null, b: null };
        applyCams(); applyMarks();
      } else if (panelApi()) panelApi().restoreCamera();
      else document.querySelector('.mx-panel-own')?.scrollTo(0, 0);
    }
    if (action === 'active-tab' && S.secondary && S.following && !S.offline) {
      S.ownerPage = S.ownerPage === initialPage ? alternatePage : initialPage;
    }
    if ((action === 'navigate' || action === 'active-tab') && readOnly() && !S.offline && !S.denied) {
      S[pageKey] = S[pageKey] === initialPage ? alternatePage : initialPage;
      S.notice = 'The leader changed page. Your group followed, with the same comparison.';
      render();
      return;
    }
    mount();
  }, true);
  document.addEventListener('keydown', event => {
    if (event.key !== 'Escape' || !S.presence) return;
    if (S.peopleMenu) {
      event.stopImmediatePropagation();
      S.peopleMenu = false;
      document.querySelector('.p76-sheet')?.remove();
      return;
    }
    // Let the page close its own picker, dialog or change card first.
    if (event.defaultPrevented || event.target.closest('input,textarea,select,[contenteditable="true"]') ||
        (admin ? S.pop || S.linkState || S.inv || S.adminScale : S.cal || S.one || S.dcard || S.stepper)) return;
    if (S.pending) { event.stopImmediatePropagation(); S.pending = null; S.notice = ''; mount(); return; }
    if (readOnly()) {
      event.stopImmediatePropagation();
      stop();
      mount();
    }
  }, true);
  const requested = new URLSearchParams(location.search).get('screen') || location.hash.slice(1);
  if (cases.some(([id]) => id === requested)) {
    openNum(requested);
    const section = new URLSearchParams(location.search).get('section');
    if (admin && SETTINGS_NODES.some(node => node.key === section)) go({fpage:section, peopleMenu:false});
  } else render();
})();
