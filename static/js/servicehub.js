document.addEventListener('DOMContentLoaded', () => {
  if (window.bootstrap) document.querySelectorAll('.toast-container .toast').forEach(el => bootstrap.Toast.getOrCreateInstance(el, {delay:5000}).show());
});
