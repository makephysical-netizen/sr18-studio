// CSS handles the tabs offline. Announce each selection without moving focus.
(() => {
  const root = document.getElementById('crossing-evidence');
  if (!root) return;
  const radios = Array.from(root.querySelectorAll('input[name="ev-choice"]'));
  const panels = Array.from(root.querySelectorAll('.ev-panel'));
  const status = root.querySelector('[role="status"]');
  function announce() {
    const selected = radios.find(option => option.checked);
    if (!selected) return;
    const current = panels.find(panel => panel.id === selected.getAttribute('aria-controls'));
    if (!current) return;
    for (const panel of panels) {
      panel.setAttribute('aria-hidden', String(panel !== current));
    }
    const cells = current.querySelectorAll('.ev-values strong');
    status.textContent = current.querySelector('h3').textContent +
      ' Counted ' + cells[0].textContent + '. For review ' + cells[1].textContent +
      '. Unresolved ' + cells[2].textContent + '.';
  }
  root.addEventListener('change', announce);
  window.addEventListener('pageshow', announce);
  announce();
})();
