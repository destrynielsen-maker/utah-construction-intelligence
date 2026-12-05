(() => {
  const key = 'utah-dashboard-appearance';
  const system = window.matchMedia('(prefers-color-scheme: dark)');
  let appearance = 'system';
  try {
    const saved = localStorage.getItem(key);
    if (saved === 'light' || saved === 'dark') appearance = saved;
  } catch {
    // The current page still works when browser storage is restricted.
  }

  function apply() {
    document.documentElement.dataset.appearance = appearance === 'system'
      ? (system.matches ? 'dark' : 'light')
      : appearance;
  }

  apply();
  system.addEventListener('change', () => {
    if (appearance === 'system') apply();
  });
  document.addEventListener('DOMContentLoaded', () => {
    const control = document.getElementById('appearance');
    control.value = appearance;
    control.parentElement.hidden = false;
    control.addEventListener('change', () => {
      appearance = control.value;
      apply();
      try {
        localStorage.setItem(key, appearance);
      } catch {
        // The selection continues to apply on this page.
      }
    });
  }, {once: true});
})();
