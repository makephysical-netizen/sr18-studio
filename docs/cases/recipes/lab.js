// Fixed synthetic inputs only. No analytics, file uploads or background requests.
'use strict';
(() => {
  const el = id => document.getElementById(id);
  const lab = el('experiment');
  if (!lab) return;
  const cfg = JSON.parse(el('case-data').textContent);
  const controls = Array.from(lab.querySelectorAll('button[data-view]'));
  const names = cfg.views.map(v => v.code);
  const chartArea = el('graph');
  let current = null;
  let choice = 0;
  function graph() {
    if (!current) return;
    chartArea.innerHTML = chart(current, false, chartArea.clientWidth < 490);
  }
  function error() {
    el('lab-message').textContent = 'Could not run this example. Save the CSV and try it in Quick Checks.';
    el('lab-message').hidden = false;
    el('interactive').hidden = true;
    el('copy-steps').hidden = true;
  }
  function show(index, push) {
    const view = cfg.views[index];
    const csv = cfg.inputs[view.file];
    const data = Quick.parse(cfg.task, csv);
    current = Quick.analyse(data, view.setting === null ? undefined : view.setting);
    const values = current.stats.map(s => s[1]).join('|');
    if (values !== view.expected || current.gaps !== view.gaps) throw Error('Fixture check failed');
    const facts = [];
    for (const [label, value] of current.stats) {
      const cell = document.createElement('div');
      const number = document.createElement('strong');
      number.textContent = value;
      cell.append(label, number);
      facts.push(cell);
    }
    el('numbers').replaceChildren(...facts);
    el('legend').replaceChildren(...current.lines.map(row => {
      const item = document.createElement('span');
      item.textContent = row.name;
      return item;
    }));
    el('take').textContent = view.outcome;
    el('readout').textContent = view.reason;
    if (cfg.task === 'people') {
      el('inspect').textContent = current.body.filter(x=>x[6]).map(x=>x[0]+' s '+x[6]).join(' · ') || 'No line crossing';
    } else if (cfg.task === 'warehouse') {
      const sample = current.body.find(row => row[0]===5);
      el('inspect').textContent = 'At 5 s · '+(sample[4]+sample[5])+' of 2 bays meet the timer';
    } else if (current.gaps) {
      el('inspect').textContent = 'Observation gap detected · The timer restarted';
    } else {
      el('inspect').textContent = '';
    }
    el('inspect').hidden = !el('inspect').textContent;
    el('input-link').href = 'recipes/csv/' + view.file;
    el('input-link').download = view.file;
    el('selected-file').textContent = view.file;
    el('run-code').textContent = cfg.install + 'python ' + cfg.script + (view.argument ? ' '+view.argument : '') + ' > ' + view.file;
    el('setting-note').textContent = view.note;
    el('repro').value = [
      cfg.title + ' / ' + view.label,
      cfg.url + '#lab-'+view.code,
      'Input file · '+view.file, 'Setting · '+view.note,
      'Reference result · ' + current.stats.map(([k,v])=>k+' '+v).join(', '),
      'What did I try?', 'What happened?', 'What did I expect?'
    ].join('\n');
    el('repro').hidden = true;
    el('copy-status').textContent = '';
    controls.forEach((button, i)=>button.setAttribute('aria-pressed', String(i===index)));
    el('interactive').hidden = false;
    el('copy-steps').hidden = false;
    choice = index;
    graph();
    if (push) {
      try { history.replaceState(null,'','#lab-'+view.code); } catch (_) { /* offline */ }
    }
  }
  function run(index, push = false) {
    try { show(index, push); } catch (e) { error(); }
  }
  function selectHash() {
    const code = location.hash.slice(5);
    return location.hash.startsWith('#lab-') && names.includes(code) ? names.indexOf(code) : 0;
  }
  controls.forEach((button,i)=>button.addEventListener('click',()=>run(i,true)));
  el('copy-steps').addEventListener('click', async () => {
    const target = el('repro');
    const original = choice;
    try {
      await navigator.clipboard.writeText(target.value);
      if (original === choice) el('copy-status').textContent = 'Copied. Add what you saw before posting.';
    } catch (_) {
      if (original !== choice) return;
      target.hidden = false;
      target.focus();
      target.select();
      el('copy-status').textContent = 'Copy the selected steps and add your observation.';
    }
  });
  window.addEventListener('hashchange',()=>{ if (location.hash.startsWith('#lab-')) run(selectHash()); });
  window.addEventListener('resize',graph);
  const initial = selectHash();
  run(initial);
  if (location.hash.startsWith('#lab-') && names.includes(location.hash.slice(5))) {
    lab.scrollIntoView({block:'start'});
  }
})();
