/* Local UI for Custom Keymap's existing binding picker and splice editor. */
(() => {
  const modal = document.getElementById('kemodal');
  const body = document.getElementById('ke-body');
  const frame = modal.querySelector('.modal');
  frame.setAttribute('role', 'dialog');
  frame.setAttribute('aria-modal', 'true');
  frame.setAttribute('aria-labelledby', 'ke-title');
  body.classList.add('binding-form');

  const wrappers = { LSHFT:'LS', LALT:'LA', LCTRL:'LC', LGUI:'LG', RSHFT:'RS', RALT:'RA', RCTRL:'RC', RGUI:'RG' };
  const titles = { behavior:'Behavior', kc:'Key Code', layer:'Layer', mod:'Hold modifier', opt:'Parameter' };
  const catalog = KeyCatalog.KEYCODES.concat(KeyCatalog.MODIFIERS);
  const behaviorCode = def => def.tmpl.startsWith('&') ? def.tmpl.split(' ')[0] : def.options?.[0].v.split(' ')[0] || '';

  function customHoldTap(name, definition) {
    if (definition?.type !== 'hold-tap' || definition.tap !== '&kp') return null;
    const hold = { '&kp': 'mod', '&mo': 'layer' }[definition.hold];
    if (!hold) return null;
    return { id:`custom:${name}`, label:`${name} (Hold/Tap)`, tmpl:`&${name} {${hold}} {kc}`,
      needs:[hold, 'kc'], holdTap:true };
  }

  const listBehaviors = allBehaviorDefs;
  allBehaviorDefs = () => {
    const defs = listBehaviors();
    const custom = Array.from(CUSTOM_BEHAVIORS, ([name, definition]) => customHoldTap(name, definition)).filter(Boolean);
    return [...defs.slice(0, -1), ...custom, ...defs.slice(-1)];
  };

  const parseBehavior = guessBehavior;
  guessBehavior = binding => {
    const parsed = parseBehavior(binding);
    // Media keys use the same &kp + Key Code workflow as letters and symbols.
    if (parsed.id === 'media') return { id:'kp', fields:{ kc:binding.trim().slice(4).trim() } };
    if (parsed.id !== 'raw') return parsed;
    const match = binding?.trim().match(/^&(\w+)\s+(\S+)\s+(\S+)$/);
    if (!match) return parsed;
    const [, name, hold, tap] = match;
    const def = customHoldTap(name, CUSTOM_BEHAVIORS.get(name));
    if (!def || (def.needs[0] === 'layer' && !/^\d+$/.test(hold))) return parsed;
    return { id:def.id, fields:{ [def.needs[0]]:hold, kc:tap } };
  };

  function button(label, action, className = 'btn-s') {
    const el = document.createElement('button');
    el.type = 'button';
    el.className = className;
    el.textContent = label;
    el.addEventListener('click', action);
    return el;
  }

  function keyParts(field) {
    let code = KE_STATE[field];
    const mods = [];
    for (let match; (match = code.match(/^(LS|LA|LC|LG|RS|RA|RC|RG)\((.+)\)$/)); ) {
      mods.push(match[1]);
      code = match[2];
    }
    return { code, mods };
  }

  function keyWithModifiers(code, mods) {
    return mods.reduceRight((value, mod) => `${mod}(${value})`, code);
  }

  function positionPreview() {
    const sample = document.createElement('div');
    sample.className = 'binding-sample';
    if (EDIT_CUR && LOCAL_LAYOUTS[0]) {
      const board = document.createElement('div');
      board.className = 'binding-mini-board';
      board.setAttribute('aria-hidden', 'true');
      LOCAL_LAYOUTS[0].forEach((key, index) => {
        const cap = document.createElement('span');
        cap.style.gridColumn = Math.round(key.x / 100) + 1;
        cap.style.gridRow = Math.round(key.y / 100) + 1;
        cap.classList.toggle('is-current', index === EDIT_CUR.ki);
        board.append(cap);
      });
      sample.append(board);
    }
    const preview = document.createElement('code');
    preview.className = 'binding-current';
    preview.textContent = buildBinding();
    sample.append(preview);
    return sample;
  }

  function fieldValue(field, behavior) {
    if (field === 'behavior') return [behaviorCode(behavior), behavior.label].filter(Boolean).join(' · ');
    if (field === 'layer') return `${KE_STATE.layer} · ${LAYER_NAMES[KE_STATE.layer] || 'Layer'}`;
    if (field === 'opt') return behavior.options.find(option => option.v === KE_STATE.opt)?.label || KE_STATE.opt;
    return KE_STATE[field];
  }

  function choicesFor(kind, behavior) {
    switch (kind) {
      case 'behavior': return allBehaviorDefs().filter(def => def.id !== 'media')
        .map(def => ({ value:def.id, code:behaviorCode(def), label:def.label }));
      case 'kc': return catalog.map(key => ({ value:key.code, code:key.code, label:key.label }));
      case 'mod': return KeyCatalog.MODIFIERS.map(mod => ({ value:mod.code, code:mod.code, label:mod.label }));
      case 'layer': return LAYER_NAMES.map((name, i) => ({ value:String(i), code:String(i), label:name }));
      case 'opt': return behavior.options.map(opt => ({ value:opt.v, code:opt.v, label:opt.label }));
    }
  }

  renderKeyEditorBody = function () {
    const behavior = getBehaviorDef(KE_STATE.behavior);
    const dual = behavior.holdTap || behavior.id === 'mt' || behavior.id === 'lt';
    if (behavior.needs.includes('opt') && !KE_STATE.opt) KE_STATE.opt = behavior.options[0].v;
    frame.classList.remove('binding-picker-open');
    const fields = document.createElement('div');
    const choices = document.createElement('section');
    fields.className = 'binding-fields';
    choices.className = 'binding-choices';
    choices.hidden = true;
    const sample = positionPreview();
    fields.append(sample);
    body.replaceChildren(fields, choices);

    const triggers = new Map();
    const refresh = () => {
      sample.querySelector('.binding-current').textContent = buildBinding();
      triggers.forEach((trigger, name) => { trigger.textContent = fieldValue(name, behavior); });
      updateKePreview();
    };
    function hidePicker() {
      choices.hidden = true;
      frame.classList.remove('binding-picker-open');
      triggers.forEach(trigger => trigger.setAttribute('aria-expanded', 'false'));
    }

    function showPicker(field, kind, role) {
      hidePicker();
      const trigger = triggers.get(field);
      choices.hidden = false;
      frame.classList.add('binding-picker-open');
      trigger.setAttribute('aria-expanded', 'true');
      const head = document.createElement('div');
      head.className = 'binding-choices-head';
      const heading = document.createElement('h4');
      const pickerTitle = kind === 'kc' ? 'Available Keycodes' : (behavior.optLabel && field === 'opt' ? behavior.optLabel : titles[field]);
      heading.textContent = role ? `${role} · ${pickerTitle}` : pickerTitle;
      head.append(heading, button('Свернуть', () => { hidePicker(); trigger.focus(); }));
      choices.replaceChildren(head);

      if (kind === 'kc') {
        const modifierGroup = document.createElement('div');
        modifierGroup.className = 'binding-mods';
        modifierGroup.setAttribute('role', 'group');
        modifierGroup.setAttribute('aria-label', 'Modifiers');
        for (const [label, wrapper] of Object.entries(wrappers)) {
          const item = document.createElement('label');
          const check = document.createElement('input');
          check.type = 'checkbox';
          check.checked = keyParts(field).mods.includes(wrapper);
          check.addEventListener('change', () => {
            const { code, mods } = keyParts(field);
            KE_STATE[field] = keyWithModifiers(code, check.checked ? [...mods, wrapper] : mods.filter(mod => mod !== wrapper));
            refresh();
          });
          item.append(check, label);
          modifierGroup.append(item);
        }
        choices.append(modifierGroup);
      }

      const search = document.createElement('input');
      search.type = 'search';
      search.className = 'kc-search';
      search.autocomplete = 'off';
      search.placeholder = 'Поиск…';
      search.setAttribute('aria-label', heading.textContent);
      const list = document.createElement('div');
      list.className = 'binding-list';
      const options = choicesFor(kind, behavior);
      choices.append(search, list);

      function drawOptions() {
        const q = search.value.trim().toLowerCase();
        const matches = options.filter(opt => `${opt.code} ${opt.label}`.toLowerCase().includes(q));
        const exact = opt => opt.code.toLowerCase() === q || opt.label.toLowerCase() === q;
        if (q) matches.sort((a, b) => Number(exact(b)) - Number(exact(a)));
        const active = kind === 'kc' ? keyParts(field).code : KE_STATE[field];
        list.replaceChildren(...matches.map(option => {
          const item = button('', () => {
            if (field === 'behavior') {
              selectBehavior(option.value);
              body.querySelector('.binding-field button').focus();
              return;
            }
            KE_STATE[field] = kind === 'kc' ? keyWithModifiers(option.value, keyParts(field).mods) : option.value;
            refresh();
            list.querySelector('[aria-pressed="true"]')?.setAttribute('aria-pressed', 'false');
            item.setAttribute('aria-pressed', 'true');
          }, '');
          const code = document.createElement('code');
          code.textContent = option.code;
          item.append(option.label, code);
          item.setAttribute('aria-pressed', String(option.value === active));
          return item;
        }));
        if (!matches.length) list.textContent = 'Ничего не найдено';
      }
      search.addEventListener('input', drawOptions);
      search.addEventListener('keydown', event => {
        if (event.key === 'Enter' || event.key === 'ArrowDown') {
          event.preventDefault();
          const first = list.querySelector('button');
          if (event.key === 'Enter') first?.click();
          else first?.focus();
        }
      });
      drawOptions();
      search.focus();
    }

    function appendField(name, title, kind = name, role = '') {
      const row = document.createElement('div');
      row.className = 'binding-field';
      const label = document.createElement('span');
      label.textContent = title;
      const trigger = button(fieldValue(name, behavior), () => {
        if (trigger.getAttribute('aria-expanded') === 'true') hidePicker();
        else showPicker(name, kind, role);
      });
      trigger.setAttribute('aria-expanded', 'false');
      triggers.set(name, trigger);
      row.append(label, trigger);
      if (role) {
        const group = document.createElement('fieldset');
        group.className = 'binding-arm';
        const legend = document.createElement('legend');
        legend.textContent = role;
        group.append(legend, row);
        fields.append(group);
      } else {
        fields.append(row);
      }
    }
    appendField('behavior', 'Behavior');
    if (behavior.needs.length) {
      const heading = document.createElement('h4');
      heading.textContent = 'Parameters';
      fields.append(heading);
    }
    for (const name of behavior.needs) {
      if (name !== 'raw') {
        const kind = dual && name === 'mod' ? 'kc' : name;
        const role = dual ? (name === 'kc' ? 'Tap' : 'Hold') : '';
        appendField(name, (name === 'opt' && behavior.optLabel) || titles[kind], kind, role);
        continue;
      }
      const label = document.createElement('label');
      label.textContent = 'Raw binding';
      const raw = document.createElement('input');
      raw.className = 'kc-search';
      raw.value = KE_STATE.raw;
      raw.setAttribute('aria-label', 'Raw binding');
      raw.addEventListener('input', () => { KE_STATE.raw = raw.value; refresh(); });
      fields.append(label, raw);
    }
    refresh();
    requestAnimationFrame(() => {
      if (modal.classList.contains('on') && !frame.contains(document.activeElement)) triggers.get('behavior').focus();
    });
  };
})();
